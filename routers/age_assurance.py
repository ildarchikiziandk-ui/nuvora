"""Закрытая страница возраста и ручная очередь сигналов. Persona пока не подключена."""
from fastapi import APIRouter, Depends, Form, Request
from sqlalchemy.orm import Session, joinedload
from sqlalchemy import func

import models
import config
from database import get_db
from deps import current_user, log_mod, redirect, render, base_context, templates
from services import age_assurance as ages, ratelimit, social

router = APIRouter()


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
    query=db.query(models.AgeReviewSignal.user_id,func.max(models.AgeReviewSignal.created_at).label('latest')).filter(
        models.AgeReviewSignal.status.in_(('new','requested')))
    if username:
        query=query.filter(models.AgeReviewSignal.user_id==(uid or -1))
    elif scope=='risk':
        query=query.filter(models.AgeReviewSignal.stated_age<config.MIN_AGE)
    grouped=query.group_by(models.AgeReviewSignal.user_id).order_by(func.max(models.AgeReviewSignal.created_at).desc()).offset((page-1)*20).limit(21).all()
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
        if not sources and key!=uid:continue
        if not username and scope=='risk' and assessment['estimated_min'] is not None and assessment['estimated_min']>=config.MIN_AGE:continue
        declared=ages.declared_age(person)
        mismatch=(declared is not None and assessment['estimated_min'] is not None
                  and not assessment['estimated_min']<=declared<=assessment['estimated_max'])
        subjects.append({'person':person,'assessment':assessment,'sources':sources if username else sources[:10],
                         'declared_age':declared,'declared_mismatch':mismatch,'source_count':len(sources)})
    subjects.sort(key=lambda item:item['assessment']['priority'],reverse=True)
    ctx.update(subjects=subjects,lookup_missing=bool(username and not uid),username=username,scope=scope,
               page=page,more=len(grouped)>20)
    response=templates.TemplateResponse(request,'age_reviews_v2.html',ctx)
    response.headers['Cache-Control']='private, no-store'
    return response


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
        if action=='request' and (row.stated_age>=config.MIN_AGE or (bundle['assessment']['estimated_min'] is not None and bundle['assessment']['estimated_min']>=config.MIN_AGE)):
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
