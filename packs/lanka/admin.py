import json

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import UploadFile

import auth
from database import get_db
from .content import FIELDS, KINDS, NAV, apply, bounded_int, period, prepare, snapshot, text, yes
from .models import Audit, Checklist, Choice, Entry, Family, LoginSession, Member, Revision, Trip
from .security import ROLES, can_edit, login_value, valid_password
from .web import ROOT, audit, commit, fail, member_for, page, redirect, validated_form

router = APIRouter()
ADMIN = ROOT + "/admin"
DEFAULT_TASKS = {
    "Документы": ("Загранпаспорт", "Авиабилеты", "Страховка", "Разрешение на въезд при необходимости", "Подтверждения бронирований", "Копии важных документов"),
    "Одежда": ("Футболки", "Шорты", "Купальные принадлежности", "Головной убор", "Пляжная обувь", "Кроссовки",
               "Лёгкая кофта для Эллы", "Дождевик", "Закрытая одежда для храмов"),
    "Здоровье и комфорт": ("Солнцезащитный крем SPF 50", "Репеллент", "Индивидуальная аптечка", "Пластыри",
                           "Антисептик", "Личные лекарства", "Водонепроницаемый чехол", "Маска и трубка для снорклинга"),
    "Техника": ("Телефон", "Зарядные устройства", "Пауэрбанк", "Переходник", "Наушники", "Офлайн-карты"),
    "Перед вылетом": ("Проверить документы", "Проверить время рейса", "Проверить вес багажа", "Подтвердить трансфер",
                      "Зарядить устройства", "Проверить наличные", "Скачать приложения"),
}


def founder(request, db):
    user = auth.get_current_user(request, db)
    if not user or not user.is_owner or user.co_owner or user.is_blocked:
        raise HTTPException(404)


def admin_for(request, db, organizers=False):
    member = member_for(request, db)
    if isinstance(member, Response):
        return member
    if member.role not in ({"admin", "organizer"} if organizers else {"admin"}):
        raise HTTPException(404)
    return member


def families(db):
    return db.scalars(select(Family).order_by(Family.id)).all()


def member_values(db, form):
    family = db.get(Family, int(form["family_id"])) if form.get("family_id") else None
    role = form.get("role", "adult")
    child = (role == "child" or yes(form.get("child")))
    if role not in ROLES or (child and role != "child"):
        raise ValueError("Несовместимые возраст и роль.")
    if not family and role != "admin":
        raise ValueError("Выберите семью участника.")
    starts, ends = period(form.get("starts", ""), form.get("ends", ""))
    if family and (starts < family.starts or ends > family.ends):
        raise ValueError("Период участника должен входить в период семьи.")
    return {
        "login": login_value(form.get("login", "")), "name": text(form.get("name", ""), 100, True),
        "family_id": family.id if family else None, "role": role, "child": child, "starts": starts, "ends": ends,
        "disabled": [s for s in form.getlist("disabled") if s in NAV and s not in {"home", "profile"}],
    }


async def create_member(db, form, **overrides):
    values = member_values(db, form) | overrides
    password = form.get("password", "")
    if not valid_password(password):
        raise ValueError("Временный пароль должен содержать минимум 12 символов и занимать до 72 байт.")
    member = Member(**values, password=await run_in_threadpool(auth.hash_password, password))
    db.add(member)
    db.flush()
    if member.family_id:
        for category, tasks in DEFAULT_TASKS.items():
            db.add_all(Checklist(member_id=member.id, category=category, title=task) for task in tasks)
    return member


@router.get("/admin/lanka")
def link_from_nuvora(request: Request, db=Depends(get_db)):
    founder(request, db)
    if db.scalar(select(Member.id).where(Member.role == "admin").limit(1)):
        return redirect(ADMIN)
    return page(request, "bootstrap", trip=db.get(Trip, 1))


@router.post("/admin/lanka")
async def bootstrap(request: Request, db=Depends(get_db)):
    founder(request, db)
    form = await validated_form(request)
    if db.scalar(select(Member.id).where(Member.role == "admin").limit(1)):
        raise HTTPException(409)
    try:
        form = type(form)([(k, v) for k, v in form.multi_items() if k not in {"role", "family_id", "child"}] + [("role", "admin")])
        member = await create_member(db, form, id=1)
        audit(db, member, "Создан главный администратор", member.id)
        commit(db)
    except (ValueError, TypeError, IntegrityError) as exc:
        db.rollback()
        return fail(request, None, "Администратор уже создан или логин занят." if isinstance(exc, IntegrityError) else str(exc))
    return redirect(ROOT)


@router.get(ADMIN)
@router.get(ADMIN + "/{view}")
def overview(request: Request, view: str = "overview", db=Depends(get_db)):
    member = admin_for(request, db, organizers=True)
    if isinstance(member, Response):
        return member
    editable = {k: v for k, v in KINDS.items() if can_edit(member, k)}
    if view not in {"overview", "members", "families", "sources", "log", "settings"} | editable.keys():
        raise HTTPException(404)
    if member.role != "admin" and view in {"members", "families", "sources", "log", "settings"}:
        raise HTTPException(404)
    entries = []
    if view in editable:
        query = select(Entry).where(Entry.kind == view)
        if member.role == "organizer":
            # Family-specific records require the chief administrator.
            query = query.where(Entry.family_id.is_(None))
        entries = db.scalars(query.order_by(Entry.day.asc().nulls_last(), Entry.id)).all()
    if view == "sources":
        entries = db.scalars(select(Entry).order_by(Entry.kind, Entry.id)).all()
    return page(request, "admin", member, "admin", view=view, editable=editable, entries=entries,
                audit_rows=db.scalars(select(Audit).order_by(Audit.id.desc()).limit(100)).all() if view == "log" else [],
                members=db.scalars(select(Member).where(Member.removed.is_(False)).order_by(Member.id)).all() if view == "members" else [],
                families=families(db) if member.role == "admin" else [], trip=db.get(Trip, 1))


@router.post(ADMIN + "/members/save")
async def save_member(request: Request, db=Depends(get_db)):
    actor = admin_for(request, db)
    if isinstance(actor, Response):
        return actor
    form = await validated_form(request)
    try:
        target_id = int(form.get("member_id") or 0)
        if not target_id:
            target = await create_member(db, form)
            action = "Создан участник"
        else:
            target = db.get(Member, target_id)
            if not target or target.removed:
                raise HTTPException(404)
            operation = form.get("operation", "edit")
            if target.id == 1 and operation in {"block", "remove"}:
                raise ValueError("Первого администратора нельзя заблокировать или удалить.")
            if operation == "edit":
                values = member_values(db, form)
                if (target.id == 1 and values["role"] != "admin") or (target.child and values["role"] != "child"):
                    raise ValueError("Эту роль изменить нельзя.")
                had_family = bool(target.family_id)
                for key, value in values.items():
                    setattr(target, key, value)
                if target.family_id and not had_family and not db.scalar(select(Checklist.id).where(Checklist.member_id == target.id).limit(1)):
                    for category, tasks in DEFAULT_TASKS.items():
                        db.add_all(Checklist(member_id=target.id, category=category, title=task) for task in tasks)
                action = "Изменена учётная запись"
            elif operation == "reset":
                password = form.get("password", "")
                if not valid_password(password):
                    raise ValueError("Укажите временный пароль из 12 символов или больше (до 72 байт).")
                target.password = await run_in_threadpool(auth.hash_password, password)
                target.change_password = True
                action = "Сброшен пароль"
            elif operation in {"block", "unblock", "revoke", "remove"}:
                if operation == "remove":
                    if form.get("confirmation") != target.login:
                        raise ValueError("Для удаления введите текущий логин участника.")
                    target.removed = True
                    from secrets import token_hex
                    target.login = f"removed-{token_hex(12)}"
                    target.name = "Удалённый участник"
                    target.password = ""
                    target.blocked = True
                    target.family_id = None
                if operation in {"block", "unblock"}:
                    target.blocked = operation == "block"
                action = {"block": "Заблокирован участник", "unblock": "Разблокирован участник",
                          "revoke": "Завершены сессии", "remove": "Удалена учётная запись"}[operation]
            else:
                raise ValueError("Неизвестное действие.")
            target.generation += 1
            db.query(LoginSession).filter(LoginSession.member_id == target.id).delete(synchronize_session=False)
        audit(db, actor, action, target.id)
        commit(db)
    except (ValueError, TypeError) as exc:
        db.rollback()
        return fail(request, actor, str(exc))
    except IntegrityError:
        db.rollback()
        return fail(request, actor, "Этот логин занят.")
    return redirect(ADMIN + "/members")


def family_values(form):
    starts, ends = period(form.get("starts", ""), form.get("ends", ""))
    scenarios = [bounded_int(value.strip(), 0, 100_000_000) for value in (form.get("scenarios") or "").split(",") if value.strip()]
    if scenarios and (len(scenarios) != 3 or scenarios != sorted(scenarios)):
        raise ValueError("Укажите три сценария в порядке возрастания.")
    return {"name": text(form.get("name", ""), 100, True), "starts": starts, "ends": ends,
            "nightly": bounded_int(form.get("nightly", ""), 0, 10_000_000), "scenarios": scenarios}


@router.post(ADMIN + "/families/save")
async def save_family(request: Request, db=Depends(get_db)):
    actor = admin_for(request, db)
    if isinstance(actor, Response):
        return actor
    form = await validated_form(request)
    try:
        family_id = int(form.get("family_id") or 0)
        values = family_values(form)
        if family_id:
            family = db.get(Family, family_id)
            if not family:
                raise HTTPException(404)
            for key, value in values.items():
                setattr(family, key, value)
        else:
            family = Family(**values)
            db.add(family)
        audit(db, actor, "Сохранена семья", family_id or "новая")
        commit(db)
    except (ValueError, TypeError) as exc:
        db.rollback()
        return fail(request, actor, str(exc))
    return redirect(ADMIN + "/families")


@router.post(ADMIN + "/settings/save")
async def save_trip(request: Request, db=Depends(get_db)):
    actor = admin_for(request, db)
    if isinstance(actor, Response):
        return actor
    form = await validated_form(request)
    try:
        starts, ends = period(form.get("starts", ""), form.get("ends", ""))
        trip = db.get(Trip, 1) or Trip(id=1)
        trip.starts, trip.ends = starts, ends
        db.add(trip)
        audit(db, actor, "Изменены даты путешествия", 1)
        commit(db)
    except (ValueError, TypeError) as exc:
        db.rollback()
        return fail(request, actor, str(exc))
    return redirect(ADMIN + "/settings")


def editable_entry(db, member, kind, entry_id, lock=False):
    if kind not in KINDS or not can_edit(member, kind):
        raise HTTPException(404)
    if not entry_id:
        return None
    if lock and db.bind.dialect.name == "sqlite":
        db.connection().exec_driver_sql("UPDATE lanka_entry SET version = version WHERE id = ?", (entry_id,))
    stmt = select(Entry).where(Entry.id == entry_id, Entry.kind == kind)
    entry = db.scalar(stmt.with_for_update() if lock else stmt)
    if not entry or (member.role != "admin" and entry.family_id):
        raise HTTPException(404)
    return entry


@router.get(ADMIN + "/edit/{kind}")
@router.get(ADMIN + "/edit/{kind}/{entry_id}")
def edit(request: Request, kind: str, entry_id: int = 0, db=Depends(get_db)):
    actor = admin_for(request, db, organizers=True)
    if isinstance(actor, Response):
        return actor
    entry = editable_entry(db, actor, kind, entry_id)
    versions = db.scalars(select(Revision).where(Revision.entry_id == entry_id).order_by(Revision.id.desc()).limit(25)).all() if entry else []
    state = (entry.draft or snapshot(entry)) if entry else {"data": {}, "status": "verify"}
    return page(request, "edit", actor, "admin", kind=kind, entry=entry, state=state,
                fields=FIELDS[kind], versions=versions, families=families(db) if actor.role == "admin" else [])


@router.post(ADMIN + "/edit/{kind}/{entry_id}")
async def save_entry(request: Request, kind: str, entry_id: int, db=Depends(get_db)):
    actor = admin_for(request, db, organizers=True)
    if isinstance(actor, Response):
        return actor
    form = await validated_form(request)
    try:
        entry = editable_entry(db, actor, kind, entry_id, lock=True)
        if entry and int(form.get("version") or 0) != entry.version:
            raise ValueError("Запись уже изменилась. Откройте свежую версию.")
        operation = form.get("operation", "publish")
        if operation == "restore":
            revision = db.get(Revision, int(form.get("revision") or 0))
            if not entry or not revision or revision.entry_id != entry.id:
                raise HTTPException(404)
            state = revision.snapshot
        else:
            state = prepare(db, kind, form, {key: form.get(f"field_{key}", "") for key in FIELDS[kind]})
        if actor.role != "admin" and state["family_id"]:
            raise HTTPException(404)
        if kind == "polls" and entry and operation != "draft" and state["data"].get("options") != entry.data.get("options"):
            if db.scalar(select(Choice.member_id).where(Choice.entry_id == entry.id).limit(1)) is not None:
                raise ValueError("Варианты голосования с уже поданными голосами менять нельзя. Создайте новое голосование.")
        if entry is None:
            entry = Entry(kind=kind)
            apply(entry, state)
            entry.published = False
            db.add(entry)
            db.flush()
        if operation == "draft":
            entry.draft = state
        else:
            db.add(Revision(entry_id=entry.id, author_id=actor.id, snapshot=snapshot(entry)))
            apply(entry, state)
            entry.draft = None
        entry.version += 1
        from .models import utcnow
        entry.updated = utcnow()
        audit(db, actor, "Сохранена запись " + kind, entry.id)
        commit(db)
    except (ValueError, TypeError) as exc:
        db.rollback()
        return fail(request, actor, str(exc))
    return redirect(ADMIN + f"/edit/{kind}/{entry.id}")


@router.post(ADMIN + "/import")
async def import_initial(request: Request, db=Depends(get_db)):
    actor = admin_for(request, db)
    if isinstance(actor, Response):
        return actor
    form = await validated_form(request)
    upload = form.get("data")
    try:
        if not isinstance(upload, UploadFile):
            raise ValueError("Выберите JSON-файл путеводителя.")
        raw = await upload.read(256 * 1024 + 1)
        if len(raw) > 256 * 1024:
            raise ValueError("Файл должен занимать до 256 КБ.")
        payload = json.loads(raw)
        trip_data = payload["trip"]
        starts, ends = period(trip_data["starts"], trip_data["ends"])
        if db.bind.dialect.name == "sqlite":
            db.connection().exec_driver_sql("UPDATE lanka_member SET generation = generation WHERE id = 1")
        else:
            db.scalar(select(Member).where(Member.id == 1).with_for_update())
        if db.get(Trip, 1) or db.scalar(select(Family.id).limit(1)) or db.scalar(select(Entry.id).limit(1)):
            raise ValueError("Начальные данные можно загрузить один раз, пока программа и семьи пусты.")
        db.add(Trip(id=1, starts=starts, ends=ends))
        index = {}
        for record in payload["families"]:
            family = Family(**family_values(record))
            db.add(family)
            db.flush()
            index[record["key"]] = family.id
        if len(payload["entries"]) > 400:
            raise ValueError("В файле слишком много записей.")
        entries = {}
        keyed = {}
        for record in payload["entries"]:
            kind = record["kind"]
            values = record | {"family_id": index.get(record.get("family"))}
            if record.get("family") and not values["family_id"]:
                raise ValueError("В записи указана неизвестная семья.")
            entry = Entry(kind=kind)
            apply(entry, prepare(db, kind, values, record.get("fields", {})))
            db.add(entry)
            db.flush()
            entries[entry.id] = (entry, record)
            if record.get("key"):
                if record["key"] in keyed:
                    raise ValueError("Ключ записи встречается несколько раз.")
                keyed[record["key"]] = entry.id
        for entry, record in entries.values():
            fields = dict(entry.data)
            if entry.kind == "route":
                if record.get("related"):
                    fields["place_ids"] = ",".join(str(keyed[key]) for key in record["related"])
                if record.get("exclude_families"):
                    fields["exclude_families"] = ",".join(str(index[key]) for key in record["exclude_families"])
            if entry.kind == "excursions" and record.get("transfer"):
                fields["transport_id"] = str(keyed[record["transfer"]])
            if entry.kind == "transport" and record.get("flight"):
                fields["flight_id"] = str(keyed[record["flight"]])
            entry.data = fields
        audit(db, actor, "Загружена исходная программа", len(payload["entries"]))
        commit(db)
    except (ValueError, KeyError, TypeError, UnicodeError, AttributeError, IntegrityError):
        db.rollback()
        return fail(request, actor, "Не удалось загрузить исходные данные. Проверьте формат файла и убедитесь, что программа и семьи пусты.")
    return redirect(ADMIN + "/route")
