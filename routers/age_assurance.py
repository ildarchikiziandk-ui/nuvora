"""Закрытая страница возраста и ручная очередь сигналов. Persona пока не подключена."""
from fastapi import APIRouter, Depends, Form, Request
from sqlalchemy.orm import Session, joinedload
from sqlalchemy import func, or_, and_

import models
import config
from database import get_db
from deps import current_user, log_mod, redirect, render, base_context, templates
from services import age_assurance as ages, ratelimit, social

router = APIRouter()


@router.get('/connection-check',include_in_schema=False)
def connection_check():
    from fastapi.responses import HTMLResponse
    from pathlib import Path
    return HTMLResponse((Path(__file__).resolve().parents[1]/'templates/connection_check.html').read_text(),headers={'Cache-Control':'no-store','X-Robots-Tag':'noindex, nofollow'})


@router.get("/settings/age")
def age_page(request: Request, db: Session = Depends(get_db)):
    user = current_user(request, db)
    if not user:
        return redirect("/login")
    response = render(request, db, "age_assurance.html", sidebar=False, **ages.form_context())
    response.headers["Cache-Control"] = "private, no-store"
    return response


@router.get("/admin/age-reviews")
def age_reviews(request: Request, username: str='', scope: str='risk', page: int=1, db: Session = Depends(get_db)):
    user = current_user(request, db)
    if not social.can_mod(user):
        return render(request, db, "error.html", status_code=403, code=403,
                      title="Нет доступа", text="Раздел доступен модераторам.")
    ages.purge_expired(db)
    db.commit()
    ctx=base_context(request,db)
    username=username.strip().lstrip('@')[:30]
    scope='all' if scope=='all' else 'risk'
    page=max(1,min(1000,page))
    lookup=db.query(models.User.id).filter(func.lower(models.User.username)==username.lower()).first() if username else None
    uid=lookup[0] if lookup else None
    # Profile dates are declarations too; they must not disappear merely because
    # no public text signal has ever been collected for an older account.
    latest=db.query(models.AgeReviewSignal.user_id.label('uid'),func.max(models.AgeReviewSignal.created_at).label('latest')).filter(
        models.AgeReviewSignal.status.in_(('new','requested')))
    if scope=='risk' and not username:
        latest=latest.filter(models.AgeReviewSignal.stated_age<config.MIN_AGE)
    latest=latest.group_by(models.AgeReviewSignal.user_id).subquery()
    today=ages.utc_today()
    cutoff=today.replace(year=today.year-config.MIN_AGE) if not (today.month==2 and today.day==29) else today.replace(year=today.year-config.MIN_AGE,day=28)
    young_dates=or_(*(and_(field>cutoff.isoformat(),field<=today.isoformat())
                     for field in (models.User.birthday,models.User.private_birth_date)))
    query=db.query(models.User.id.label('user_id'),latest.c.latest).outerjoin(latest,latest.c.uid==models.User.id)
    if username:
        query=query.filter(models.User.id==(uid or -1))
    else:
        query=query.filter(or_(latest.c.uid.isnot(None),young_dates,models.User.age_check_requested==True))
    grouped=query.order_by(latest.c.latest.desc(),models.User.id).offset((page-1)*20).limit(21).all()
    ids=[row.user_id for row in grouped[:20]]
    if uid and uid not in ids:ids.append(uid)
    bundles=ages.review_assessments(db,ids)
    if any(b['invalid_ids'] for b in bundles.values()):
        ages.discard_unavailable(db,bundles);db.commit()
        bundles=ages.review_assessments(db,ids)
    valid_ids=set().union(*(b['valid_ids'] for b in bundles.values())) if bundles else set()
    rows=db.query(models.AgeReviewSignal).filter(models.AgeReviewSignal.id.in_(valid_ids)).options(
        joinedload(models.AgeReviewSignal.author)).order_by(models.AgeReviewSignal.created_at.desc(),models.AgeReviewSignal.id.desc()).all() if valid_ids else []
    subjects=[]
    for key in ids:
        bundle=bundles[key];person=bundle['user'];assessment=bundle['assessment']
        if person is None:continue
        sources=[r for r in rows if r.user_id==key]
        profile_age=ages.declared_age(person,'birthday')
        declared=ages.declared_age(person)
        young_profile=any(age is not None and age<config.MIN_AGE for age in (profile_age,declared))
        if not sources and key!=uid and not young_profile and not ages.manual_requested(person):continue
        if not username and scope=='risk' and assessment['estimated_min'] is not None and assessment['estimated_min']>=config.MIN_AGE and not young_profile and not ages.manual_requested(person):continue
        declared=ages.declared_age(person)
        mismatch=(declared is not None and assessment['estimated_min'] is not None
                  and not assessment['estimated_min']<=declared<=assessment['estimated_max'])
        subjects.append({'person':person,'assessment':assessment,'sources':sources if username else sources[:10],
                         'manual_requested':ages.manual_requested(person),'profile_age':profile_age,'declared_age':declared,'declared_mismatch':mismatch,'source_count':len(sources)})
    subjects.sort(key=lambda item:item['assessment']['priority'],reverse=True)
    ctx.update(subjects=subjects,lookup_missing=bool(username and not uid),username=username,scope=scope,
               page=page,more=len(grouped)>20,age_review_enabled=config.AGE_REVIEW_ENABLED)
    response=templates.TemplateResponse(request,'age_reviews_v2.html',ctx)
    response.headers['Cache-Control']='private, no-store'
    return response


@router.post('/admin/age-notice/{user_id}')
def age_notice(user_id: int, request: Request, action: str=Form('request'),reason: str=Form(''),db: Session=Depends(get_db)):
    actor=current_user(request,db)
    if not social.can_mod(actor):
        from fastapi.responses import JSONResponse
        return JSONResponse({'ok':False},status_code=403)
    if not ratelimit.hit(f'age-notice:{actor.id}',30,3600):
        from fastapi.responses import JSONResponse
        return JSONResponse({'ok':False},status_code=429)
    target=db.get(models.User,user_id)
    if not target or action not in ('request','withdraw'):
        from fastapi.responses import JSONResponse
        return JSONResponse({'ok':False},status_code=400)
    reason=reason.strip()[:500]
    if action=='request' and not reason:
        from fastapi.responses import JSONResponse
        return JSONResponse({'ok':False,'error':'Укажите основание ручного запроса.'},status_code=400)
    from services import prefs
    import json
    data=dict(prefs._raw(target));active=ages.manual_requested(target)
    if (action=='request')!=active:
        data['age_manual_request']=action=='request'
        target.prefs=json.dumps(data,ensure_ascii=False)
        target._prefs_cache=data
        ages.refresh_request(db,target.id)
        log_mod(db,actor,'age_manual_'+action,target.username,reason)
        db.commit()
    from urllib.parse import quote
    return redirect('/admin/age-reviews?username='+quote(target.username,safe=''))


@router.post('/admin/age-recheck')
def recheck_age(request: Request, username: str=Form(''),db: Session=Depends(get_db)):
    user=current_user(request,db)
    if not social.can_mod(user):
        from fastapi.responses import JSONResponse
        return JSONResponse({'ok':False},status_code=403)
    if not ratelimit.hit(f'age-recheck:{user.id}',10,3600):
        from fastapi.responses import JSONResponse
        return JSONResponse({'ok':False},status_code=429)
    from urllib.parse import quote
    name=username.strip().lstrip('@')[:30]
    person=db.query(models.User).filter(func.lower(models.User.username)==name.lower()).first()
    if person:
        ages.recheck_public(db,person)
        log_mod(db,user,'age_recheck',str(person.id));db.commit()
    return redirect('/admin/age-reviews?username='+quote(name,safe=''))


@router.post("/admin/age-reviews/{signal_id}")
def review_age(signal_id: int, request: Request, action: str = Form(""), db: Session = Depends(get_db)):
    user = current_user(request, db)
    if not social.can_mod(user):
        from fastapi.responses import JSONResponse
        return JSONResponse({"ok": False}, status_code=403)
    if not ratelimit.hit(f"age-review:{user.id}", 60, 3600):
        from fastapi.responses import JSONResponse
        return JSONResponse({"ok": False}, status_code=429)
    ages.purge_expired(db)
    row = db.get(models.AgeReviewSignal, signal_id)
    if not row or action not in ("request", "dismiss"):
        db.commit()
        return redirect("/admin/age-reviews")
    if action=='request':
        bundle=ages.review_assessments(db,[row.user_id])[row.user_id]
        if row.id not in bundle['valid_ids']:
            ages.discard_unavailable(db,{row.user_id:bundle})
            db.commit()
            return redirect('/admin/age-reviews')
        if (row.stated_age>=config.MIN_AGE or (bundle['assessment']['estimated_min'] is not None and bundle['assessment']['estimated_min']>=config.MIN_AGE)):
            db.commit()
            return redirect('/admin/age-reviews')
    if row.status == "new" and action == "request":
        row.status = "requested"
    elif row.status in ("new", "requested") and action == "dismiss":
        row.status = "dismissed"
    else:
        return redirect("/admin/age-reviews")
    db.flush()
    ages.refresh_request(db, row.user_id)
    log_mod(db, user, "age_review_" + action, str(row.id))
    db.commit()
    return redirect("/admin/age-reviews")

# Keep the single-use AI enrollment available with the age feature package.
from routers.ai_signup import router as ai_signup_router
router.include_router(ai_signup_router)
