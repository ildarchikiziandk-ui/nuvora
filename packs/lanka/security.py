import hashlib
import hmac
import re
import secrets
from datetime import timedelta

from fastapi import HTTPException
from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

import auth
import config
from .models import LoginLimit, LoginSession, Member, utcnow

SESSION = "__Secure-lanka" if config.COOKIE_SECURE else "lanka-session"
CSRF = "__Host-lanka-csrf" if config.COOKIE_SECURE else "lanka-csrf"
ROLES = {"admin": "Главный администратор", "organizer": "Организатор", "adult": "Взрослый участник", "child": "Детский аккаунт"}
DUMMY = "$2b$12$4Vxt8m9uHUFDHQx60RNvsehoQXZU3vv5xfoV6H6u5.igx0MQufD56"


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def login_value(value):
    value = (value or "").strip().lower()
    if not re.fullmatch(r"[a-z0-9][a-z0-9_.-]{2,39}", value):
        raise ValueError("Логин должен содержать 3–40 латинских букв, цифр, точек, дефисов или подчёркиваний.")
    return value


def valid_password(value):
    return isinstance(value, str) and len(value) >= 12 and len(value.encode()) <= 72


def current(request, db):
    raw = request.cookies.get(SESSION, "")
    if not raw or len(raw) > 100:
        return None
    return db.scalar(
        select(Member).join(LoginSession, LoginSession.member_id == Member.id).where(
            LoginSession.digest == digest(raw), LoginSession.expires > utcnow(),
            LoginSession.generation == Member.generation, Member.blocked.is_(False), Member.removed.is_(False),
        )
    )


def allowed(member, section):
    if member.role == "admin":
        return True
    if section in member.disabled:
        return False
    if section in {"budget", "documents", "flights", "shopping", "polls", "transport"}:
        return not member.child
    return True


def can_edit(member, kind):
    return member.role == "admin" or (
        member.role == "organizer" and kind in {"route", "excursions", "announcements", "polls", "transport", "places"}
    )


def signed_csrf(raw, session):
    return hmac.new(config.SECRET_KEY.encode(), f"lanka:{raw}:{session}".encode(), hashlib.sha256).hexdigest()


def csrf_context(request):
    raw = request.cookies.get(CSRF, "")
    if not re.fullmatch(r"[a-zA-Z0-9_-]{43}", raw):
        raw = secrets.token_urlsafe(32)
    return raw, signed_csrf(raw, request.cookies.get(SESSION, ""))


def attach_csrf(response, request, raw):
    if raw != request.cookies.get(CSRF):
        response.set_cookie(CSRF, raw, secure=config.COOKIE_SECURE, httponly=True, samesite="strict", path="/")


def require_csrf(request, form):
    raw = request.cookies.get(CSRF, "")
    token = form.get("csrf", "")
    if not re.fullmatch(r"[a-zA-Z0-9_-]{43}", raw):
        raise HTTPException(403)
    expected = signed_csrf(raw, request.cookies.get(SESSION, ""))
    if not isinstance(token, str) or not re.fullmatch(r"[a-f0-9]{64}", token) or not hmac.compare_digest(token, expected):
        raise HTTPException(403)


def consume_attempt(db, login, ip):
    import time

    now = int(time.time())
    until = (now // 900 + 1) * 900
    table = LoginLimit.__table__
    db.query(LoginLimit).filter(LoginLimit.expires < now).delete(synchronize_session=False)
    insert = sqlite_insert if db.bind.dialect.name == "sqlite" else pg_insert
    permitted = True
    for key, limit in ((f"client:{ip}", 20), (f"login:{login}", 8)):
        key = hmac.new(config.SECRET_KEY.encode(), key.encode(), hashlib.sha256).hexdigest()
        statement = insert(table).values(key=key, count=1, expires=until)
        statement = statement.on_conflict_do_update(
            index_elements=[table.c.key], set_={"count": table.c.count + 1}, where=table.c.count < limit,
        )
        permitted = bool(db.execute(statement).rowcount) and permitted
    db.commit()
    return permitted


def verify(db, login, password, ip):
    if not consume_attempt(db, login, ip):
        raise HTTPException(429, headers={"Retry-After": "900"})
    member = db.scalar(select(Member).where(Member.login == login))
    password_ok = valid_password(password) and auth.verify_password(password, member.password if member else DUMMY)
    if not password_ok or member is None or member.blocked or member.removed:
        return None
    return member


def start(response, db, member_id, generation, remember, previous=None):
    raw = secrets.token_urlsafe(32)
    lifetime = timedelta(days=30) if remember else timedelta(hours=12)
    now = utcnow()
    touched = db.execute(update(Member).where(
        Member.id == member_id, Member.generation == generation, Member.blocked.is_(False), Member.removed.is_(False),
    ).values(last_login=now))
    if touched.rowcount != 1:
        db.rollback()
        return False
    db.query(LoginSession).filter(LoginSession.expires <= now).delete(synchronize_session=False)
    if previous:
        db.query(LoginSession).filter(LoginSession.digest == digest(previous)).delete(synchronize_session=False)
    db.add(LoginSession(
        digest=digest(raw), member_id=member_id, generation=generation, expires=now + lifetime,
    ))
    db.commit()
    response.set_cookie(SESSION, raw, secure=config.COOKIE_SECURE, httponly=True, samesite="strict",
                        path="/lanka", max_age=int(lifetime.total_seconds()) if remember else None)
    return True


def end(response, request, db):
    raw = request.cookies.get(SESSION)
    if raw:
        db.query(LoginSession).filter(LoginSession.digest == digest(raw)).delete(synchronize_session=False)
        db.commit()
    response.delete_cookie(SESSION, path="/lanka", secure=config.COOKIE_SECURE, httponly=True, samesite="strict")
