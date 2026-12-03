from fastapi import HTTPException
from fastapi.responses import RedirectResponse
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from deps import templates
from .content import KINDS, NAV, STATUS
from .models import Audit, Entry
from .security import ROLES, allowed, attach_csrf, csrf_context, current, require_csrf

ROOT = "/lanka"
PRIMARY = ("home", "route", "map", "places", "profile")


def path(section):
    return ROOT if section == "home" else f"{ROOT}/{section}"


def page(request, template, member=None, section="", status=200, **values):
    raw, token = csrf_context(request)
    context = {
        "member": member, "section": section, "nav": NAV, "primary": PRIMARY, "path": path,
        "csrf": token, "roles": ROLES, "allowed": allowed, "statuses": STATUS, "kinds": KINDS, **values,
    }
    response = templates.TemplateResponse(request, f"lanka/{template}.html", context, status_code=status)
    attach_csrf(response, request, raw)
    return response


def redirect(to=ROOT):
    return RedirectResponse(to, status_code=303)


def member_for(request, db, section=None, api=False, permit_change=False):
    member = current(request, db)
    if not member:
        if api:
            raise HTTPException(401)
        return redirect(ROOT)
    if member.change_password and not permit_change:
        if api:
            raise HTTPException(403)
        return redirect(f"{ROOT}/password")
    if section and not allowed(member, section):
        raise HTTPException(404)
    return member


async def validated_form(request):
    form = await request.form(max_files=1, max_fields=150, max_part_size=256 * 1024)
    require_csrf(request, form)
    return form


def fail(request, member, error, status=422):
    return page(request, "error", member, status=status, error=error)


def commit(db):
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise ValueError("Запись уже существует или была изменена одновременно. Обновите страницу.") from exc


def audit(db, member, action, target):
    db.add(Audit(member_id=member.id if member else None, action=action, target=str(target)))


def entry_for(db, member, entry_id, expected=None, lock=False):
    if lock and db.bind.dialect.name == "sqlite":
        # SQLite начинает транзакцию на первой записи. Берём блокировку до чтения версии/голосов.
        db.connection().exec_driver_sql("UPDATE lanka_entry SET version = version WHERE id = ?", (entry_id,))
    query = select(Entry).where(Entry.id == entry_id)
    row = db.scalar(query.with_for_update() if lock else query)
    if not row or not row.published or (expected and row.kind != expected) or not allowed(member, row.kind):
        raise HTTPException(404)
    if row.kind != "route" and member.role != "admin" and row.family_id not in {None, member.family_id}:
        raise HTTPException(404)
    return row
