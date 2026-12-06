"""Возраст со слов пользователя и ограниченные сигналы для ручного разбора.

Здесь нет определения возраста по лицу, интересам, времени активности или манере
письма. Число в тексте — утверждение, а не измерение возраста человека.
"""
import re
import json
import hashlib
from datetime import date, datetime, timedelta, timezone

import config
import models
from services import prefs, timezones

POLICY_VERSION = 1
RETENTION_DAYS = 30
# Намеренно узко: самостоятельная фраза от первого лица, без цитат и продолжений.
# Даже «мне 12 лет» может быть шуткой; сигнал никогда сам не ограничивает аккаунт.
STATEMENT = re.compile(r"^\s*(?:мне\s+([1-9]\d?)\s+(?:лет|год|года)|i\s+am\s+([1-9]\d?)\s+years?\s+old)[.!]?\s*$", re.I)


def utc_today():
    return datetime.now(timezone.utc).date()


def age_on(born, today):
    return today.year - born.year - ((today.month, today.day) < (born.month, born.day))


def parse_birth_date(value, today=None):
    today = today or utc_today()
    value = (value or "").strip()
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        raise ValueError("Укажите дату рождения полностью: день, месяц и год.")
    try:
        born = date.fromisoformat(value)
    except ValueError:
        raise ValueError("Проверьте дату рождения: такой даты нет.") from None
    if born > today or age_on(born, today) > 120:
        raise ValueError("Проверьте дату рождения.")
    if age_on(born, today) < config.MIN_AGE:
        raise ValueError(f"Регистрация доступна с {config.MIN_AGE} лет. Если дата указана ошибочно, исправьте её.")
    return born.isoformat()


def form_context():
    return {"birth_date_max": utc_today().isoformat()}


def incomplete(user):
    return bool(user and user.age_policy_version >= POLICY_VERSION and not user.private_birth_date)


def public_comments(db,now):
    from sqlalchemy.orm import aliased
    from sqlalchemy import or_
    author=aliased(models.User)
    return db.query(models.Comment).join(models.Post,models.Post.id==models.Comment.post_id).join(author,author.id==models.Post.user_id).filter(
        models.Post.visibility=='all',models.Post.is_published==True,models.Post.scheduled_at.is_(None),models.Post.community_id.is_(None),
        or_(models.Post.is_draft==False,models.Post.is_draft.is_(None)),or_(models.Post.is_archived==False,models.Post.is_archived.is_(None)),
        or_(models.Post.expires_at.is_(None),models.Post.expires_at>now),author.is_private==False,author.is_paused==False,
        prefs.sql_flag_off(author.prefs,'guests_hidden'))


def observe(db, kind, source, user):
    """Только новый открытый текст; без внешних API, фото, OCR и личных сообщений.

    Вызывается до commit в той же транзакции; уникальность источника подавляет
    повторы. Возраст ниже порога лишь попадает в очередь ручного разбора.
    """
    if not config.AGE_REVIEW_ENABLED:
        return
    if user.is_private or user.is_paused or prefs.get(user, "guests_hidden"):
        return
    now = datetime.utcnow()
    if kind == "post":
        if (source.visibility != "all" or not source.is_published or source.is_repost
                or source.is_archived or source.scheduled_at or source.community_id
                or (source.expires_at and source.expires_at <= now)):
            return
        text = source.content or ""
    elif kind == "story":
        if (source.audience != "all" or user.who_can_see_stories != "all"
                or source.expires_at <= now):
            return
        text = source.text_overlay or ""
    elif kind == "comment":
        from services import social
        parent=db.get(models.Post,source.post_id)
        if not public_comments(db,now).filter(models.Comment.id==source.id).first() or not social.can_view_post(db,None,parent):return
        text=source.content or ""
    elif kind == "profile":
        text = user.bio or ""
    else:
        return
    from services import age_evidence
    from services.semantic_review import enqueue
    if kind in ("post","story"):enqueue(db, kind, source, user)
    evidence = age_evidence.extract(text, timezones.to_local(now if kind=='profile' else (getattr(source, 'edited_at', None) or source.created_at or now), user).date())
    digest = hashlib.sha256(text.encode()).hexdigest()
    db.flush()
    row = db.query(models.AgeReviewSignal).filter_by(source_kind=kind, source_id=source.id).first()
    if row and row.source_hash == digest:
        return
    if not evidence:
        if row:
            uid = row.user_id
            db.delete(row)
            db.flush()
            refresh_request(db, uid)
        return
    if not row:
        row = models.AgeReviewSignal(user_id=user.id, source_kind=kind, source_id=source.id)
        db.add(row)
    row.stated_age = min(e['lower'] for e in evidence)
    row.evidence_json = json.dumps(evidence)
    row.source_hash = digest
    row.created_at = now
    row.status = 'new'
    db.flush()
    refresh_request(db, user.id)


def recheck_public(db, user):
    """Explicit moderator action: bounded recent public sources, never messages."""
    if not config.AGE_REVIEW_ENABLED or user.is_private or user.is_paused or prefs.get(user,'guests_hidden'):
        return
    from services import social
    if social.is_active_block(user):return
    from sqlalchemy import or_
    now=datetime.utcnow();cutoff=now-timedelta(days=RETENTION_DAYS)
    posts=db.query(models.Post).filter(models.Post.user_id==user.id,models.Post.created_at>=cutoff,
        models.Post.visibility=='all',models.Post.is_published==True,
        or_(models.Post.is_draft==False,models.Post.is_draft.is_(None)),
        or_(models.Post.is_repost==False,models.Post.is_repost.is_(None)),
        or_(models.Post.is_archived==False,models.Post.is_archived.is_(None)),
        models.Post.scheduled_at.is_(None),models.Post.community_id.is_(None),
        or_(models.Post.expires_at.is_(None),models.Post.expires_at>now)).order_by(models.Post.created_at.desc(),models.Post.id.desc()).limit(80).all()
    for comment in public_comments(db,now).filter(models.Comment.user_id==user.id,models.Comment.created_at>=cutoff).order_by(models.Comment.id.desc()).limit(40):
        observe(db,'comment',comment,user)
    observe(db,'profile',user,user)
    for post in posts:observe(db,'post',post,user)
    if user.who_can_see_stories=='all':
        stories=db.query(models.Story).filter(models.Story.user_id==user.id,models.Story.created_at>=cutoff,
            models.Story.audience=='all',models.Story.expires_at>now).order_by(models.Story.created_at.desc()).limit(20).all()
        for story in stories:observe(db,'story',story,user)


def assessment(db, user_id):
    return review_assessments(db, [user_id])[user_id]['assessment']


def review_assessments(db, user_ids):
    """Batch current, public evidence. Never read messages, images or private posts."""
    from services import age_evidence, social
    from sqlalchemy import func
    now = datetime.utcnow()
    user_ids = list(dict.fromkeys(user_ids))
    if not user_ids:
        return {}
    rank = db.query(models.AgeReviewSignal.id.label('id'), func.row_number().over(
        partition_by=models.AgeReviewSignal.user_id,
        order_by=((models.AgeReviewSignal.status=='requested').desc(),models.AgeReviewSignal.created_at.desc(), models.AgeReviewSignal.id.desc())).label('position')).filter(
        models.AgeReviewSignal.user_id.in_(user_ids), models.AgeReviewSignal.status.in_(('new','requested')),
        models.AgeReviewSignal.created_at >= now-timedelta(days=RETENTION_DAYS)).subquery()
    rows = db.query(models.AgeReviewSignal).join(rank, rank.c.id==models.AgeReviewSignal.id).filter(rank.c.position<=80).all()
    users = {u.id:u for u in db.query(models.User).filter(models.User.id.in_(user_ids))}
    eligible={uid for uid,u in users.items() if not u.is_private
              and not u.is_paused and not social.is_active_block(u) and not prefs.get(u,'guests_hidden')}
    from sqlalchemy import or_
    from sqlalchemy.orm import load_only
    sources = {}
    for kind,model in (('post',models.Post),('story',models.Story)):
        ids = list({r.source_id for r in rows if r.source_kind==kind})
        allowed=eligible if kind=='post' else {uid for uid in eligible if users[uid].who_can_see_stories=='all'}
        for start in range(0,len(ids),500):
            query=db.query(model).filter(model.id.in_(ids[start:start+500]),model.user_id.in_(allowed))
            if kind=='post':
                query=query.filter(model.visibility=='all',model.is_published==True,
                    or_(model.is_draft==False,model.is_draft.is_(None)),
                    or_(model.is_repost==False,model.is_repost.is_(None)),
                    or_(model.is_archived==False,model.is_archived.is_(None)),
                    model.scheduled_at.is_(None),model.community_id.is_(None),
                    or_(model.expires_at.is_(None),model.expires_at>now)).options(load_only(
                        model.id,model.user_id,model.content,model.created_at,model.edited_at,model.visibility,
                        model.is_published,model.is_draft,model.is_repost,model.is_archived,model.scheduled_at,model.community_id,model.expires_at))
            else:
                query=query.filter(model.audience=='all',model.expires_at>now).options(load_only(
                    model.id,model.user_id,model.text_overlay,model.created_at,model.expires_at,model.audience))
            sources.update({(kind,obj.id):obj for obj in query})
    comment_ids=[r.source_id for r in rows if r.source_kind=='comment']
    if comment_ids:
        sources.update({('comment',obj.id):obj for obj in public_comments(db,now).filter(models.Comment.id.in_(comment_ids),models.Comment.user_id.in_(eligible))})
    sources.update({('profile',uid):users[uid] for uid in eligible})
    collected = {uid:[] for uid in user_ids}
    valid = {uid:set() for uid in user_ids}
    invalid = {uid:set() for uid in user_ids}
    for row in rows:
        user = users.get(row.user_id)
        obj = sources.get((row.source_kind,row.source_id))
        available = bool(user and obj and (obj.id if row.source_kind=='profile' else obj.user_id)==user.id
                         and not user.is_private and not user.is_paused and not social.is_active_block(user)
                         and not prefs.get(user,'guests_hidden'))
        if available and row.source_kind=='post':
            available = (obj.visibility=='all' and obj.is_published and not obj.is_draft and not obj.is_repost
                         and not obj.is_archived and not obj.scheduled_at and not obj.community_id
                         and (not obj.expires_at or obj.expires_at>now))
            text = obj.content or ''
        elif available and row.source_kind=='comment':
            available=social.can_view_post(db,None,db.get(models.Post,obj.post_id))
            text=obj.content or ''
        elif available and row.source_kind=='profile':
            text = user.bio or ''
        elif available:
            available = obj.audience=='all' and user.who_can_see_stories=='all' and obj.expires_at>now
            text = obj.text_overlay or ''
        else:
            text = ''
        if not available or (row.source_hash and hashlib.sha256(text.encode()).hexdigest()!=row.source_hash):
            invalid[row.user_id].add(row.id)
            continue
        # Re-evaluate only already collected sources using the current parser.
        day=timezones.to_local(row.created_at if row.source_kind=='profile' else (getattr(obj,'edited_at',None) or obj.created_at or now),user).date()
        items=age_evidence.extract(text,day)
        if not items or (not row.source_hash and not any(e['lower']<=row.stated_age<=e['upper'] for e in items)):
            invalid[row.user_id].add(row.id)
            continue
        try:
            previous=json.loads(row.evidence_json or '[]')
            contexts={e.get('semantic_context') for e in previous if isinstance(e,dict)} if isinstance(previous,list) else set()
        except (ValueError,TypeError):
            contexts=set()
        context=next((v for v in ('quoted','joke','uncertain') if v in contexts),None)
        if context:
            for item in items:item['semantic_context']=context
        collected[row.user_id].extend(items)
        valid[row.user_id].add(row.id)
    return {uid:{'user':users.get(uid),'valid_ids':valid[uid],'invalid_ids':invalid[uid],
                 'assessment':age_evidence.aggregate(collected[uid],config.MIN_AGE,
                     timezones.to_local(now,users.get(uid)).date())} for uid in user_ids}


def discard_unavailable(db, reports):
    """Remove invalid derived metadata and withdraw obsolete review invitations."""
    for uid,bundle in reports.items():
        if bundle['invalid_ids']:
            db.query(models.AgeReviewSignal).filter(models.AgeReviewSignal.id.in_(bundle['invalid_ids'])).delete(synchronize_session=False)
            db.flush()
            refresh_request(db,uid)


def declared_age(user, field="private_birth_date"):
    """For the restricted moderation UI only. Do not expose the private date."""
    try:
        born=date.fromisoformat(getattr(user,field,None) or '')
        today=timezones.to_local(datetime.utcnow(),user).date()
        age=age_on(born,today)
        return age if born<=today and 0<=age<=120 else None
    except (ValueError,TypeError,AttributeError):
        return None


def purge_expired(db):
    """Удаляем сигналы через 30 дней; сырой текст и фото никогда не копируем."""
    cutoff = datetime.utcnow() - timedelta(days=RETENTION_DAYS)
    user_ids = {row.user_id for row in db.query(models.AgeReviewSignal).filter(
        models.AgeReviewSignal.created_at < cutoff)}
    db.query(models.AgeReviewSignal).filter(models.AgeReviewSignal.created_at < cutoff).delete(synchronize_session=False)
    for uid in user_ids:
        refresh_request(db, uid)


def manual_requested(user):
    return bool(user and prefs._raw(user).get('age_manual_request') is True)


def refresh_request(db, uid):
    user = db.get(models.User, uid)
    if user:
        user.age_check_requested = manual_requested(user) or db.query(models.AgeReviewSignal.id).filter_by(
            user_id=uid, status="requested").first() is not None
