"""Закрытая страница возраста и ручная очередь сигналов. Persona пока не подключена."""
from fastapi import APIRouter, Depends, Form, Request
from sqlalchemy.orm import Session

import models
import config
from database import get_db
from deps import current_user, log_mod, redirect, render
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
def age_reviews(request: Request, db: Session = Depends(get_db)):
    user = current_user(request, db)
    if not social.can_mod(user):
        return render(request, db, "error.html", status_code=403, code=403,
                      title="Нет доступа", text="Раздел доступен модераторам.")
    ages.purge_expired(db)
    db.commit()
    rows = db.query(models.AgeReviewSignal).filter(
        models.AgeReviewSignal.status.in_(("new", "requested")),
        models.AgeReviewSignal.stated_age < config.MIN_AGE
    ).order_by(models.AgeReviewSignal.created_at.desc()).limit(100).all()
    assessments = {uid: ages.assessment(db, uid) for uid in {row.user_id for row in rows}}
    rows.sort(key=lambda row: assessments[row.user_id]["priority"], reverse=True)
    response = render(request, db, "age_reviews.html", rows=rows, assessments=assessments)
    response.headers["Cache-Control"] = "private, no-store"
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
