from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse, Response
from sqlalchemy.orm import Session

import models
import csv
import io
from datetime import datetime, timedelta
from urllib.parse import urlencode
from sqlalchemy import func, or_
from services import prefs
from routers.posts import read_payload
from database import get_db
from deps import current_user, json_error, login_redirect, redirect, base_context, templates
from routers.posts import wants_json

router = APIRouter()

FILTERS = {
    "all": None,
    "mentions": ("mention",),
    "likes": ("like", "whale", "reaction", "comment_like", "repost", "story_reaction"),
    "comments": ("comment", "reply"),
    "follows": ("follow", "follow_request", "follow_accept"),
    "system": ("system", "achievement", "level", "raffle", "support", "support_reply", "group_invite", "moderation"),
}


def _filtered(db, user, f='all', q='', unread=False, days=0, actor=0):
    query = db.query(models.Notification).filter(models.Notification.user_id == user.id,
                                                 models.Notification.type != 'promo')
    if FILTERS.get(f):
        query = query.filter(models.Notification.type.in_(FILTERS[f]))
    if unread:
        query = query.filter(models.Notification.is_read == False)
    if days in (1, 7, 30, 90):
        query = query.filter(models.Notification.created_at >= datetime.utcnow() - timedelta(days=days))
    actor = min(max(0, actor), 9223372036854775807)
    if actor > 0:
        query = query.filter(models.Notification.from_user_id == actor)
    needle = q.strip()[:120].casefold()
    if needle:
        fold = func.nv_casefold if db.bind.dialect.name == 'sqlite' else func.lower
        query = query.filter(or_(fold(models.Notification.text).contains(needle, autoescape=True),
            models.Notification.from_user.has(or_(fold(models.User.username).contains(needle, autoescape=True),
                                                   fold(models.User.name).contains(needle, autoescape=True)))))
    return query


@router.get("/notifications")
def notifs_page(request: Request, f: str = "all", q: str = '', unread: bool = False, days: int = 0,
                actor: int = 0, page: int = 1, order: str = 'new', db: Session = Depends(get_db)):
    user = current_user(request, db)
    if not user:
        return login_redirect(request)
    ctx = base_context(request, db)
    f = f if f in FILTERS else 'all'
    page = max(1, min(page, 10000))
    days = days if days in (1, 7, 30, 90) else 0
    order = order if order in ('new', 'old') else 'new'
    query = _filtered(db, user, f, q, unread, days, actor)
    from sqlalchemy.orm import joinedload
    direction = (models.Notification.created_at.asc().nulls_last(), models.Notification.id.asc()) if order == 'old' else (models.Notification.created_at.desc().nulls_last(), models.Notification.id.desc())
    rows = query.options(joinedload(models.Notification.from_user), joinedload(models.Notification.post)).order_by(*direction).offset((page-1)*50).limit(51).all()
    has_more = len(rows) > 50
    notifs = rows[:50]
    unread_ids = {n.id for n in notifs if not n.is_read}
    auto_read = not unread and not prefs.get(user, 'notification_manual_read')
    if unread_ids and auto_read:
        db.query(models.Notification).filter(models.Notification.id.in_(unread_ids), models.Notification.user_id == user.id).update({'is_read': True}, synchronize_session=False)
    requests_count = db.query(models.FollowRequest).filter_by(target_id=user.id).count()
    params = dict(f=f, q=q.strip()[:120], unread=int(unread), days=days, actor=max(0,actor), order=order)
    def url(**updates):
        return '/notifications?' + urlencode({**params, 'page': page, **updates})
    ctx.update(notifications=notifs, unread_ids=unread_ids, f=f, requests_count=requests_count,
               filters=FILTERS, notif_query=q.strip()[:120], notif_unread=unread, notif_days=days,
               notif_actor=max(0,actor), notif_order=order, notif_page=page, notif_more=has_more,
               notif_url=url, notif_export='/notifications/export.csv?' + urlencode(params))
    if auto_read:
        ctx['unread'] = max(0, ctx['unread'] - len(unread_ids))
    response = templates.TemplateResponse(request, 'notifications.html', ctx)
    if unread_ids and auto_read:
        db.commit()
    return response


@router.get('/notifications/export.csv')
def export_notifs(request: Request, f: str = 'all', q: str = '', unread: bool = False,
                  days: int = 0, actor: int = 0, order: str = 'new', db: Session = Depends(get_db)):
    user = current_user(request, db)
    if not user:
        return login_redirect(request)
    direction = (models.Notification.created_at.asc().nulls_last(), models.Notification.id.asc()) if order == 'old' else (models.Notification.created_at.desc().nulls_last(), models.Notification.id.desc())
    rows = _filtered(db,user,f,q,unread,days,actor).order_by(*direction).limit(5000).all()
    output = io.StringIO(); writer = csv.writer(output)
    writer.writerow(['Дата UTC','Тип','Текст','ID публикации'])
    for n in rows:
        text = n.text or ''
        if text.lstrip().startswith(('=', '+', '-', '@')):
            text = "'" + text
        writer.writerow([n.created_at.isoformat() if n.created_at else '', n.type, text, n.post_id or ''])
    return Response(('\ufeff' + output.getvalue()).encode('utf-8'), media_type='text/csv',
                    headers={'Content-Disposition':'attachment; filename="nuvora-notifications.csv"', 'Cache-Control':'private, no-store'})


@router.post('/notifications/selection')
async def notification_selection(request: Request, db: Session = Depends(get_db)):
    user = current_user(request, db)
    if not user:
        return json_error('auth',401)
    data = await read_payload(request)
    if not isinstance(data, dict):
        return json_error('Некорректный запрос.',400)
    raw_ids = data.get('ids', [])
    if not isinstance(raw_ids, list) or not 1 <= len(raw_ids) <= 150 or any(type(i) is not int or not 1 <= i <= 9223372036854775807 for i in raw_ids):
        return json_error('Выберите от 1 до 150 уведомлений.',400)
    query = db.query(models.Notification).filter(models.Notification.user_id==user.id, models.Notification.type!='promo', models.Notification.id.in_(raw_ids))
    action = data.get('action')
    if action in ('read','unread'):
        count = query.update({'is_read': action=='read'}, synchronize_session=False)
    elif action == 'delete':
        count = query.delete(synchronize_session=False)
    else:
        return json_error('Неизвестное действие.',400)
    db.commit()
    return JSONResponse({'ok':True,'count':count})


@router.post('/notifications/clear-read')
def clear_read_notifs(request: Request, db: Session = Depends(get_db)):
    user=current_user(request,db)
    if not user:
        return login_redirect(request)
    db.query(models.Notification).filter(models.Notification.user_id==user.id, models.Notification.is_read==True, models.Notification.type!='promo').delete(synchronize_session=False)
    db.commit()
    return redirect('/notifications')


@router.post('/notifications/{notif_id}/unread')
def mark_notification_unread(notif_id: int, request: Request, db: Session=Depends(get_db)):
    user=current_user(request,db)
    if not user:
        return json_error('auth',401)
    db.query(models.Notification).filter_by(id=notif_id,user_id=user.id).update({'is_read':False},synchronize_session=False)
    db.commit()
    return JSONResponse({'ok':True})


@router.post("/notifications/read-all")
@router.post("/notifications/read")
def notifs_read_all(request: Request, db: Session = Depends(get_db)):
    user = current_user(request, db)
    if not user:
        return login_redirect(request)
    db.query(models.Notification).filter_by(user_id=user.id, is_read=False).update({"is_read": True})
    db.commit()
    if wants_json(request):
        return JSONResponse({"ok": True})
    return redirect("/notifications")


@router.post("/notifications/clear")
def notifs_clear(request: Request, db: Session = Depends(get_db)):
    user = current_user(request, db)
    if not user:
        return login_redirect(request)
    db.query(models.Notification).filter(models.Notification.user_id == user.id, models.Notification.type != "promo").delete(synchronize_session=False)
    db.commit()
    return redirect("/notifications")


@router.post("/notifications/{notif_id}/read")
def notif_read(notif_id: int, request: Request, db: Session = Depends(get_db)):
    user = current_user(request, db)
    if not user:
        return json_error("auth", 401)
    n = db.query(models.Notification).filter_by(id=notif_id, user_id=user.id).first()
    if n:
        n.is_read = True
        db.commit()
    return JSONResponse({"ok": True})


@router.post("/notifications/{notif_id}/delete")
def notif_delete(notif_id: int, request: Request, db: Session = Depends(get_db)):
    user = current_user(request, db)
    if not user:
        return json_error("auth", 401)
    db.query(models.Notification).filter_by(id=notif_id, user_id=user.id).delete()
    db.commit()
    return JSONResponse({"ok": True})
