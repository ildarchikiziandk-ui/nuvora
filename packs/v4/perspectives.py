"""Ракурсы: independent answers before reading the other perspectives."""
from datetime import datetime

from fastapi import APIRouter, Depends, Form, HTTPException, Request, Path
from typing import Annotated
from fastapi.responses import JSONResponse
from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint, or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload, relationship

import config
import models
from database import Base, get_db
from deps import base_context, current_user, login_redirect, redirect, render, templates
from services import moderation, ratelimit, social

router = APIRouter()
Identity = Annotated[int, Path(ge=1, le=2**63-1)]


class Question(Base):
    __tablename__ = 'v4_perspective_questions'
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey('users.id'), nullable=False, index=True)
    title = Column(String(240), nullable=False)
    context = Column(Text, nullable=False, default='')
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow, index=True)
    closed = Column(Boolean, nullable=False, default=False)
    deleted = Column(Boolean, nullable=False, default=False)
    author = relationship('User')


class Answer(Base):
    __tablename__ = 'v4_perspective_answers'
    __table_args__ = (UniqueConstraint('question_id', 'user_id'),)
    id = Column(Integer, primary_key=True)
    question_id = Column(Integer, ForeignKey(Question.id), nullable=False, index=True)
    user_id = Column(Integer, ForeignKey('users.id'), nullable=False, index=True)
    text = Column(Text, nullable=False)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    hidden = Column(Boolean, nullable=False, default=False)
    author = relationship('User')


class Report(Base):
    __tablename__ = 'v4_perspective_reports'
    __table_args__ = (UniqueConstraint('answer_id', 'user_id'),)
    id = Column(Integer, primary_key=True)
    answer_id = Column(Integer, ForeignKey(Answer.id), nullable=False, index=True)
    user_id = Column(Integer, ForeignKey('users.id'), nullable=False)
    reason = Column(String(500), nullable=False)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)


def visible_users(db, user):
    """SQL visibility avoids one privacy query per answer; block wins over role."""
    followed = db.query(models.Follow.following_id).filter(models.Follow.follower_id == user.id)
    return db.query(models.User.id).filter(models.User.is_blocked == False,
        ~models.User.id.in_(social.blocked_ids(db, user) or {-1}),
        or_(models.User.is_private == False, models.User.id == user.id, models.User.id.in_(followed)))


def member(request, db):
    user = current_user(request, db)
    if user and social.is_active_block(user):
        raise HTTPException(403, 'Публикации аккаунта временно ограничены.')
    return user


def question(db, user, qid):
    q = db.query(Question).filter(Question.id == qid, Question.deleted == False,
                                 Question.user_id.in_(visible_users(db, user))).first()
    if not q:
        raise HTTPException(404, 'Вопрос недоступен.')
    return q


def allowed_text(text):
    return not config.MODERATION_ENABLED or moderation.check(text)['score'] < config.MOD_HOLD_THRESHOLD


def page(request, db, template, **values):
    response = render(request, db, template, **values)
    response.headers['Cache-Control'] = 'private, no-store'
    return response


@router.get('/perspectives')
def index(request: Request, page_no: int = 1, db: Session = Depends(get_db)):
    user = member(request, db)
    if not user:
        return login_redirect(request)
    page_no = max(1, min(1000, page_no))
    # Build base context first: its last_seen update may commit and expire objects.
    ctx = base_context(request, db)
    rows = db.query(Question).filter(Question.deleted == False, Question.user_id.in_(visible_users(db, user))).options(
        joinedload(Question.author)).order_by(Question.id.desc()).offset((page_no - 1) * 20).limit(21).all()
    ids = [q.id for q in rows[:20]]
    mine = {qid for qid, in db.query(Answer.question_id).filter(Answer.question_id.in_(ids),
              Answer.user_id == user.id, Answer.hidden == False)}
    ctx.update(questions=rows[:20], more=len(rows)>20, page_no=page_no, answered=mine)
    response = templates.TemplateResponse(request, 'v4/perspectives.html', ctx)
    response.headers['Cache-Control'] = 'private, no-store'
    return response


@router.post('/perspectives/create')
def create(request: Request, title: str = Form(''), context: str = Form(''), db: Session = Depends(get_db)):
    user = member(request, db)
    if not user:
        return login_redirect(request)
    from packs.v3.accounts import posts_locked
    if posts_locked(user):
        raise HTTPException(403, 'Публикация недоступна.')
    title, context = title.strip(), context.strip()
    if not 12 <= len(title) <= 240 or len(context)>1500:
        raise HTTPException(400, 'Вопрос: 12–240 символов, пояснение: до 1500.')
    if not ratelimit.hit(f'perspective-create:{user.id}', 5, 3600):
        raise HTTPException(429, 'Можно создать до пяти вопросов в час.')
    if not allowed_text(title+'\n'+context):
        raise HTTPException(400, 'Измените текст: сработала проверка безопасности публикаций.')
    q = Question(user_id=user.id, title=title, context=context)
    db.add(q); db.flush(); qid=q.id; db.commit()
    return redirect(f'/perspectives/{qid}')


@router.get('/perspectives/export')
def export(request: Request, db: Session=Depends(get_db)):
    user=member(request,db)
    if not user:return login_redirect(request)
    data={'questions':[{'id':q.id,'title':q.title,'context':q.context,'created_at':q.created_at.isoformat()}
          for q in db.query(Question).filter_by(user_id=user.id,deleted=False)],
          'answers':[{'question_id':a.question_id,'text':a.text,'created_at':a.created_at.isoformat()}
          for a in db.query(Answer).filter_by(user_id=user.id,hidden=False)]}
    return JSONResponse(data,headers={'Cache-Control':'private, no-store',
        'Content-Disposition':'attachment; filename="nuvora-perspectives.json"'})


@router.get('/perspectives/reports')
def reports(request: Request, page_no: int=1, db: Session = Depends(get_db)):
    user = member(request, db)
    if not user or not social.can_mod(user):
        raise HTTPException(403, 'Раздел модераторов.')
    ctx = base_context(request, db)
    page_no=max(1,min(1000,page_no))
    rows = db.query(Report, Answer, Question).join(Answer, Answer.id == Report.answer_id).join(
        Question, Question.id == Answer.question_id).filter(Answer.hidden == False, Question.deleted == False).order_by(
        Report.id.desc()).offset((page_no-1)*50).limit(51).all()
    ctx.update(reports=rows[:50], more=len(rows)>50, page_no=page_no)
    response=templates.TemplateResponse(request, 'v4/perspective_reports.html', ctx)
    response.headers['Cache-Control']='private, no-store'
    return response


@router.get('/perspectives/{qid}')
def detail(qid: Identity, request: Request, page_no: int = 1, db: Session = Depends(get_db)):
    user = member(request, db)
    if not user:
        return login_redirect(request)
    ctx = base_context(request, db)
    q=question(db, user, qid)
    mine=db.query(Answer).filter_by(question_id=qid, user_id=user.id, hidden=False).first()
    # Gate applies to authors too. Never fetch other answers before own participation.
    answers=[]; more=False; page_no=max(1,min(1000,page_no))
    if mine:
        answers=db.query(Answer).filter(Answer.question_id==qid, Answer.hidden==False,
            Answer.user_id!=user.id, Answer.user_id.in_(visible_users(db,user))).options(joinedload(Answer.author)).order_by(
            Answer.id.asc()).offset((page_no-1)*20).limit(21).all()
        more=len(answers)>20;answers=answers[:20]
    ctx.update(question=q, mine=mine, answers=answers, more=more, page_no=page_no,
               withdrawn=bool(db.query(Answer.id).filter_by(question_id=qid, user_id=user.id, hidden=True).first()),
               can_manage=q.user_id==user.id or social.can_mod_user(user,q.author))
    response=templates.TemplateResponse(request,'v4/perspective.html',ctx)
    response.headers['Cache-Control']='private, no-store'
    return response


@router.post('/perspectives/{qid}/answer')
def answer(qid: Identity, request: Request, text: str=Form(''), db: Session=Depends(get_db)):
    user=member(request,db)
    if not user:return login_redirect(request)
    from packs.v3.accounts import posts_locked
    if posts_locked(user):raise HTTPException(403,'Публикация недоступна.')
    q=question(db,user,qid)
    if q.closed:raise HTTPException(409,'Приём ответов завершён.')
    text=text.strip()
    if not 20<=len(text)<=3000:raise HTTPException(400,'Ответ: от 20 до 3000 символов.')
    if not ratelimit.hit(f'perspective-answer:{user.id}',20,3600):raise HTTPException(429,'Слишком много ответов. Попробуйте позже.')
    if not allowed_text(text):raise HTTPException(400,'Измените текст: сработала проверка безопасности публикаций.')
    # Lock/recheck closure atomically with the answer write.
    if not db.query(Question).filter_by(id=qid, closed=False, deleted=False).update({'closed':False}):
        raise HTTPException(409,'Приём ответов завершён.')
    db.add(Answer(question_id=qid,user_id=user.id,text=text))
    try:db.commit()
    except IntegrityError:
        db.rollback();raise HTTPException(409,'Вы уже ответили. Ответ нельзя менять после открытия чужих взглядов.')
    return redirect(f'/perspectives/{qid}#views')


@router.post('/perspectives/{qid}/withdraw')
def withdraw(qid:Identity,request:Request,db:Session=Depends(get_db)):
    user=member(request,db)
    if not user:return login_redirect(request)
    # Erase text, retain unique participation slot to prevent answer/reveal/edit loops.
    a=db.query(Answer).filter_by(question_id=qid,user_id=user.id).first()
    if a:a.text='';a.hidden=True;db.commit()
    return redirect(f'/perspectives/{qid}')


@router.post('/perspectives/{qid}/close')
def close(qid:Identity,request:Request,db:Session=Depends(get_db)):
    user=member(request,db)
    if not user:return login_redirect(request)
    q=question(db,user,qid)
    if q.user_id!=user.id and not social.can_mod_user(user,q.author):raise HTTPException(403,'Нет доступа.')
    q.closed=True;db.commit()
    return redirect(f'/perspectives/{qid}')


@router.post('/perspectives/{qid}/delete')
def delete(qid:Identity,request:Request,db:Session=Depends(get_db)):
    user=member(request,db)
    if not user:return login_redirect(request)
    q=question(db,user,qid)
    if q.user_id!=user.id and not social.can_mod_user(user,q.author):raise HTTPException(403,'Нет доступа.')
    db.query(Answer).filter_by(question_id=qid).update({'text':'','hidden':True},synchronize_session=False)
    q.title='Удалённый вопрос';q.context='';q.deleted=True;db.commit()
    return redirect('/perspectives')


@router.post('/perspectives/answers/{aid}/report')
def report(aid:Identity,request:Request,reason:str=Form(''),db:Session=Depends(get_db)):
    user=member(request,db)
    if not user:return login_redirect(request)
    a=db.query(Answer).filter(Answer.id==aid,Answer.hidden==False,Answer.user_id.in_(visible_users(db,user))).first()
    if not a:raise HTTPException(404,'Ответ недоступен.')
    question(db,user,a.question_id)
    if not db.query(Answer.id).filter_by(question_id=a.question_id,user_id=user.id,hidden=False).first():
        raise HTTPException(403,'Сначала добавьте свой ответ.')
    reason=reason.strip()
    if not 5<=len(reason)<=500:raise HTTPException(400,'Укажите причину: 5–500 символов.')
    if not ratelimit.hit(f'perspective-report:{user.id}',10,3600):raise HTTPException(429,'Попробуйте позже.')
    db.add(Report(answer_id=aid,user_id=user.id,reason=reason))
    try:db.commit()
    except IntegrityError:db.rollback()
    return redirect(f'/perspectives/{a.question_id}')


@router.post('/perspectives/reports/{rid}/dismiss')
def dismiss(rid:Identity,request:Request,db:Session=Depends(get_db)):
    user=member(request,db)
    if not user or not social.can_mod(user):raise HTTPException(403,'Нет доступа.')
    db.query(Report).filter_by(id=rid).delete(synchronize_session=False);db.commit()
    return redirect('/perspectives/reports')


@router.post('/perspectives/answers/{aid}/hide')
def hide(aid:Identity,request:Request,db:Session=Depends(get_db)):
    user=member(request,db)
    a=db.get(Answer,aid)
    if not user or not a or not social.can_mod_user(user,a.author):raise HTTPException(403,'Нет доступа.')
    a.hidden=True;db.commit()
    return redirect('/perspectives/reports')

# Both self-deletion and the admin's purge_user use ORM deletion of User.
# SQL-level cleanup runs in that same transaction, before a numeric ID can be reused.
from sqlalchemy import event, delete as sql_delete  # noqa: E402


@event.listens_for(models.User, 'before_delete')
def erase_account_perspectives(mapper, connection, target):
    own_questions = Question.__table__.select().with_only_columns(Question.id).where(Question.user_id == target.id)
    own_answers = Answer.__table__.select().with_only_columns(Answer.id).where(
        or_(Answer.user_id == target.id, Answer.question_id.in_(own_questions)))
    connection.execute(sql_delete(Report).where(or_(Report.user_id == target.id, Report.answer_id.in_(own_answers))))
    connection.execute(sql_delete(Answer).where(or_(Answer.user_id == target.id, Answer.question_id.in_(own_questions))))
    connection.execute(sql_delete(Question).where(Question.user_id == target.id))
