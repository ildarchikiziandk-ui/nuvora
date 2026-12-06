"""Private Pro author workspace. Old subscriptions and payment identifiers remain valid."""
from datetime import datetime
import difflib
import io
import json
import re
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import Response
from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Session

import config
import models
from database import Base, get_db
from deps import current_user, render, redirect
from services import plus, prefs

router = APIRouter()
config.BRAND_PLUS = 'Nuvora Pro'
prefs.SECTIONS['plus'] = 'Nuvora Pro'
FEATURES = [
 ('cloud','Облачные версии черновиков','До 30 версий каждого текста с восстановлением на любом устройстве'),
 ('note','Свои шаблоны публикаций','Сохраните структуру поста и создавайте по ней новые черновики'),
 ('calendar','Редакторский календарь','Планируйте материалы по датам; публикация остаётся под вашим контролем'),
 ('bookmark','Очередь чтения','Личные списки ссылок с отметками «прочитать» и «готово»'),
 ('pen','Заметки к источникам','Сохраняйте свои выводы рядом со ссылками для будущих материалов'),
 ('search','Поиск по рабочему пространству','Находите черновики, шаблоны и источники по тексту и меткам'),
 ('layers','Сравнение версий','Построчно видно, что добавлено и удалено с предыдущего сохранения'),
 ('download','Черновик в Markdown','Скачивайте текст без привязки к Nuvora'),
 ('note','Черновик в Word','Настоящий файл DOCX с заголовком и абзацами'),
 ('upload','Импорт Markdown','Продолжайте работу над текстом из собственного файла'),
 ('archive','Резервная копия мастерской','Выгружайте все личные материалы одним JSON-файлом'),
 ('refresh','Восстановление мастерской','Импортируйте копию без перезаписи существующих материалов'),
 ('pen','Библиотека подписей','Несколько готовых подписей с осознанным добавлением к тексту'),
 ('check','Проверка перед публикацией','Проверка длины, заглушек, ссылок и повторов — без заявлений об ИИ'),
 ('clock','Фокус для автора','Таймер спокойной работы, который корректно продолжается после скрытия вкладки'),
]
for _group, _entries in plus.FEATURES:
    _entries[:]=[(ic,t.replace('PLUS','Pro').replace('Plus','Pro'),d.replace('Plus','Pro')) for ic,t,d in _entries]
plus.FEATURES.append(('Новое в Pro: мастерская автора', FEATURES))
GLOBALS = {'brand_plus':'Nuvora Pro','pro_features': FEATURES}
MENU = [('/pro/workspace','pen','Мастерская Pro','Разделы')]
SLOTS = {'composer_tools':'pro/composer.html', 'settings_bottom':'pro/settings.html'}

class WorkItem(Base):
    __tablename__ = 'pro_work_items'
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey('users.id', ondelete='CASCADE'), nullable=False, index=True)
    # Bind to immutable creation time too: SQLite may recycle a deleted user id.
    identity = Column(String(40), nullable=False)
    kind = Column(String(16), nullable=False, default='draft')
    title = Column(String(160), nullable=False, default='')
    content = Column(Text, nullable=False, default='')
    notes = Column(Text, nullable=False, default='')
    tags = Column(String(300), nullable=False, default='')
    planned = Column(String(10), nullable=False, default='')
    status = Column(String(12), nullable=False, default='open')
    version = Column(Integer, nullable=False, default=1)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    updated_at = Column(DateTime, nullable=False, default=datetime.utcnow)

class WorkVersion(Base):
    __tablename__ = 'pro_work_versions'
    id = Column(Integer, primary_key=True)
    item_id = Column(Integer, ForeignKey('pro_work_items.id', ondelete='CASCADE'), nullable=False, index=True)
    content = Column(Text, nullable=False)
    title = Column(String(160), nullable=False)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)


def require(request, db, paid=True):
    user = current_user(request, db)
    if not user:
        raise HTTPException(401, 'Войдите в аккаунт')
    if paid and not plus.active(user):
        raise HTTPException(403, 'Эта возможность доступна с Nuvora Pro')
    return user


def identity(user):
    return user.created_at.isoformat()


def owned(db, user):
    return db.query(WorkItem).filter_by(user_id=user.id, identity=identity(user))


def item_for(db, user, item_id):
    row = owned(db, user).filter_by(id=item_id).first()
    if not row:
        raise HTTPException(404)
    return row


def clean(form):
    kind = str(form.get('kind') or 'draft')
    if kind not in ('draft','template','reading','signature'):
        raise HTTPException(400, 'Неизвестный тип материала')
    out = {'kind':kind}
    for key, limit in [('title',160),('content',30000),('notes',10000),('tags',300),('planned',10)]:
        value = form.get(key) or ''
        if not isinstance(value, str) or len(value)>limit:
            raise HTTPException(400, 'Материал слишком большой или имеет неверный формат')
        out[key] = value.strip()
    if not out['title']:out['title']='Без названия'
    if out['planned']:
        try:
            if not re.fullmatch(r'\d{4}-\d{2}-\d{2}',out['planned']):raise ValueError()
            datetime.strptime(out['planned'],'%Y-%m-%d')
        except ValueError:raise HTTPException(400,'Проверьте дату')
    if kind=='reading':
        try:parsed=urlsplit(out['content'])
        except ValueError:raise HTTPException(400,'Проверьте ссылку')
        if parsed.scheme not in ('http','https') or not parsed.hostname or parsed.username:
            raise HTTPException(400,'Нужна ссылка http или https')
    out['status']='done' if form.get('status')=='done' else 'open'
    return out


def snapshot(db, row):
    db.add(WorkVersion(item_id=row.id,content=row.content,title=row.title))
    db.flush()
    stale=db.query(WorkVersion).filter_by(item_id=row.id).order_by(WorkVersion.id.desc()).offset(30).all()
    for version in stale:db.delete(version)


def serialized(row):
    return {k:getattr(row,k) for k in ('id','kind','title','content','notes','tags','planned','status','version')}


def check_text(text):
    words=re.findall(r'\w+',text)
    issues=[]
    if len(text)>15000:issues.append('Больше лимита публикации Pro: 15 000 символов.')
    if re.search(r'\b(?:TODO|TBD|XXX)\b|\[(?:ссылка|имя|текст)\]',text,re.I):issues.append('Остались заглушки: проверьте текст.')
    if re.search(r'\b(\w+)\s+\1\b',text,re.I):issues.append('Есть повторяющиеся подряд слова.')
    if re.search(r'http://',text):issues.append('Есть незащищённая HTTP-ссылка; по возможности замените на HTTPS.')
    if not text.strip():issues.append('Текст пока пуст.')
    return {'characters':len(text),'words':len(words),'minutes':max(1,(len(words)+179)//180),'issues':issues}


@router.get('/pro')
@router.get('/pro/workspace')
def workspace(request: Request, q: str='', kind: str='', view: str='', db: Session=Depends(get_db)):
    user=current_user(request,db)
    if not user:return redirect('/login')
    if not plus.active(user):return redirect('/plus')
    query=owned(db,user)
    if kind in ('draft','template','reading','signature'):query=query.filter_by(kind=kind)
    if q:
        term='%'+q[:120].replace('\\','\\\\').replace('%','\\%').replace('_','\\_')+'%'
        query=query.filter(WorkItem.title.ilike(term,escape='\\')|WorkItem.content.ilike(term,escape='\\')|WorkItem.tags.ilike(term,escape='\\'))
    if view=='calendar':query=query.filter(WorkItem.planned!='').order_by(WorkItem.planned,WorkItem.id)
    else:query=query.order_by(WorkItem.updated_at.desc())
    return render(request,db,'pro/workspace.html',items=query.limit(200).all(),query=q,kind=kind,view=view)


@router.get('/pro/items/{item_id}')
def editor(item_id:int,request:Request,db:Session=Depends(get_db)):
    user=require(request,db);row=item_for(db,user,item_id)
    versions=db.query(WorkVersion).filter_by(item_id=row.id).order_by(WorkVersion.id.desc()).limit(30).all()
    previous=next((v for v in versions if v.content!=row.content or v.title!=row.title),None)
    diff=''.join(difflib.unified_diff((previous.content if previous else '').splitlines(True),row.content.splitlines(True),fromfile='Прошлая версия',tofile='Сейчас'))
    return render(request,db,'pro/editor.html',item=row,versions=versions,diff=diff,report=check_text(row.content),signatures=owned(db,user).filter_by(kind='signature').limit(50).all())


@router.get('/pro/api/items/{item_id}')
def item_json(item_id:int,request:Request,db:Session=Depends(get_db)):
    user=require(request,db)
    return Response(json.dumps(serialized(item_for(db,user,item_id)),ensure_ascii=False),media_type='application/json',headers={'Cache-Control':'no-store'})


@router.post('/pro/items')
async def create(request:Request,db:Session=Depends(get_db)):
    user=require(request,db);data=clean(await request.form())
    if owned(db,user).count()>=500:raise HTTPException(400,'Лимит мастерской: 500 материалов. Сохраните копию и освободите место.')
    row=WorkItem(user_id=user.id,identity=identity(user),**data);db.add(row);db.flush();snapshot(db,row);db.commit()
    return redirect(f'/pro/items/{row.id}')


@router.post('/pro/items/{item_id}/save')
async def save(item_id:int,request:Request,db:Session=Depends(get_db)):
    user=require(request,db);row=item_for(db,user,item_id);form=await request.form();data=clean(form)
    try:version=int(form.get('version','0'))
    except (ValueError,TypeError):raise HTTPException(400,'Неверная версия')
    # Compare-and-swap protects texts opened on two devices at once.
    count=owned(db,user).filter_by(id=row.id,version=version).update({**data,'version':version+1,'updated_at':datetime.utcnow()},synchronize_session=False)
    if not count:db.rollback();raise HTTPException(409,'Текст уже изменён на другом устройстве. Скопируйте свой текст и откройте свежую версию.')
    db.refresh(row);snapshot(db,row);db.commit();return redirect(f'/pro/items/{row.id}')


@router.post('/pro/items/{item_id}/restore/{version_id}')
def restore(item_id:int,version_id:int,request:Request,db:Session=Depends(get_db)):
    user=require(request,db);row=item_for(db,user,item_id)
    old=db.query(WorkVersion).filter_by(id=version_id,item_id=row.id).first()
    if not old:raise HTTPException(404)
    row.content,row.title=old.content,old.title;row.version+=1;row.updated_at=datetime.utcnow();snapshot(db,row);db.commit()
    return redirect(f'/pro/items/{row.id}')


@router.post('/pro/items/{item_id}/delete')
def delete(item_id:int,request:Request,db:Session=Depends(get_db)):
    user=require(request,db,paid=False);row=item_for(db,user,item_id)
    db.query(WorkVersion).filter_by(item_id=row.id).delete(synchronize_session=False);db.delete(row);db.commit();return redirect('/pro/workspace')


@router.post('/pro/items/{item_id}/copy')
def copy(item_id:int,request:Request,db:Session=Depends(get_db)):
    user=require(request,db);row=item_for(db,user,item_id)
    if owned(db,user).count()>=500:raise HTTPException(400,'Лимит: 500 материалов')
    new=WorkItem(user_id=user.id,identity=identity(user),kind='draft',title=row.title,content=row.content,notes=row.notes,tags=row.tags)
    db.add(new);db.flush();snapshot(db,new);db.commit();return redirect(f'/pro/items/{new.id}')


@router.get('/pro/items/{item_id}/export/{format}')
def export_item(item_id:int,format:str,request:Request,db:Session=Depends(get_db)):
    user=require(request,db,paid=False);row=item_for(db,user,item_id)
    if format=='md':body=('# '+row.title+'\n\n'+row.content+'\n').encode();mime='text/markdown'
    elif format=='docx':
        from zipfile import ZipFile, ZIP_DEFLATED
        from xml.sax.saxutils import escape
        buf=io.BytesIO()
        paragraphs=''.join('<w:p><w:r><w:t xml:space="preserve">'+escape(re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f]', '', t))+'</w:t></w:r></w:p>' for t in [row.title,'',*row.content.split('\n')])
        with ZipFile(buf,'w',ZIP_DEFLATED) as doc:
            doc.writestr('[Content_Types].xml','<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>')
            doc.writestr('_rels/.rels','<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>')
            doc.writestr('word/document.xml','<?xml version="1.0" encoding="UTF-8"?><w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>'+paragraphs+'</w:body></w:document>')
        body=buf.getvalue();mime='application/vnd.openxmlformats-officedocument.wordprocessingml.document'
    else:raise HTTPException(404)
    return Response(body,media_type=mime,headers={'Content-Disposition':f'attachment; filename="nuvora-{row.id}.{format}"','Cache-Control':'no-store'})


@router.get('/pro/backup')
def backup(request:Request,db:Session=Depends(get_db)):
    user=require(request,db,paid=False)
    data={'format':'nuvora-pro-1','items':[serialized(x) for x in owned(db,user).order_by(WorkItem.id).limit(500)]}
    return Response(json.dumps(data,ensure_ascii=False,indent=2),media_type='application/json',headers={'Content-Disposition':'attachment; filename="nuvora-pro.json"','Cache-Control':'no-store'})


@router.post('/pro/import')
async def import_items(request:Request,db:Session=Depends(get_db)):
    user=require(request,db);form=await request.form();upload=form.get('file')
    if not hasattr(upload,'read'):raise HTTPException(400,'Выберите файл')
    body=await upload.read(25_000_001)
    if len(body)>25_000_000:raise HTTPException(400,'Файл больше 25 МБ')
    try:
        text=body.decode('utf-8-sig')
        if (upload.filename or '').lower().endswith('.md'):
            values=[{'kind':'draft','title':(text.splitlines() or ['Импорт'])[0].lstrip('# ')[:160],'content':text}]
        else:
            data=json.loads(text)
            if not isinstance(data,dict) or data.get('format')!='nuvora-pro-1' or not isinstance(data.get('items'),list):raise ValueError()
            values=data['items']
        if len(values)>500 or owned(db,user).count()+len(values)>500:raise HTTPException(400,'Лимит: 500 материалов')
        # Validate all rows before any write. Client ids and ownership are ignored.
        values=[clean(v) if isinstance(v,dict) else (_ for _ in ()).throw(ValueError()) for v in values]
    except (ValueError,UnicodeError,TypeError):raise HTTPException(400,'Неверный файл. Нужен UTF-8 Markdown или резервная копия Nuvora Pro.')
    for value in values:
        row=WorkItem(user_id=user.id,identity=identity(user),**value);db.add(row);db.flush();snapshot(db,row)
    db.commit();return redirect('/pro/workspace')


# Account deletion also clears private materials and versions, even on SQLite without FK enforcement.
from sqlalchemy import event, select, delete as sql_delete
@event.listens_for(models.User, 'before_delete')
def purge_workspace(mapper, connection, target):
    ids=select(WorkItem.id).where(WorkItem.user_id==target.id)
    connection.execute(sql_delete(WorkVersion).where(WorkVersion.item_id.in_(ids)))
    connection.execute(sql_delete(WorkItem).where(WorkItem.user_id==target.id))
