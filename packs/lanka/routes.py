from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, Response
from sqlalchemy import select, update
from starlette.concurrency import run_in_threadpool

import auth
import config
from database import get_db
from . import activities, admin, finance, providers
from .content import (
    DIRECTION_STYLES, FIELDS, KINDS, MAP_TYPES, NAV, ZONE, coordinates, own_day, trip_phase, visible, waypoints, yes,
)
from .models import Checklist, Family, Favorite, Member, PersonalItem
from .security import SESSION, allowed, consume_attempt, current, end, login_value, start, valid_password, verify
from .web import ROOT, entry_for, fail, member_for, page, path, redirect, validated_form

router = APIRouter()
for subrouter in (admin.router, activities.router, finance.router, providers.router):
    router.include_router(subrouter)


@router.get(ROOT)
def home(request: Request, db=Depends(get_db)):
    member = current(request, db)
    if not member:
        return page(request, "login")
    if member.change_password:
        return redirect(ROOT + "/password")
    state = trip_phase(db, member)
    route_ok = allowed(member, "route")
    announcements = visible(db, member, "announcements") if allowed(member, "announcements") else []
    read = dict(db.execute(select(Favorite.object_id, Favorite.rating).where(
        Favorite.member_id == member.id, Favorite.kind == "announcement",
    )).all()) if announcements else {}
    tasks = db.scalars(select(Checklist).where(Checklist.member_id == member.id)).all() if allowed(member, "checklists") else []
    family = db.get(Family, member.family_id) if member.family_id else None
    stays = visible(db, member, "hotels") if allowed(member, "hotels") else []
    excursions = visible(db, member, "excursions") if allowed(member, "excursions") else []
    drivers = visible(db, member, "transport") if allowed(member, "transport") else []
    drivers = [row for row in drivers if row.day == state["today"] and row.data.get("phone") and row.status in {"confirmed", "booked"}]
    return page(request, "home", member, "home", state=state, route_ok=route_ok, family=family,
                announcements=announcements[-3:][::-1], unread=sum(read.get(row.id) != row.version for row in announcements),
                done=sum(task.done for task in tasks), total=len(tasks),
                stays=[row for row in stays if not yes(row.data.get("candidate")) and row.family_id in {None, member.family_id}],
                drivers=drivers, excursions=[row for row in excursions if row.day and state["today"] <= row.day <= member.ends][:3])


@router.post(ROOT + "/login")
async def login(request: Request, db=Depends(get_db)):
    form = await validated_form(request)
    try:
        username = login_value(form.get("login", ""))
    except (ValueError, AttributeError):
        username = "!invalid"
    ip = request.client.host if request.client else "unknown"
    try:
        member = await run_in_threadpool(verify, db, username, form.get("password", ""), ip)
    except HTTPException as exc:
        response = page(request, "login", status=429, error="Слишком много попыток. Попробуйте через 15 минут.")
        response.headers.update(exc.headers or {})
        return response
    if not member:
        return page(request, "login", status=401, error="Проверьте логин и пароль.")
    response = redirect(ROOT + "/password" if member.change_password else ROOT)
    success = await run_in_threadpool(start, response, db, member.id, member.generation,
                                      request.cookies.get(SESSION))
    if not success:
        return page(request, "login", status=401, error="Проверьте логин и пароль.")
    return response


@router.get(ROOT + "/password")
def password_page(request: Request, db=Depends(get_db)):
    member = member_for(request, db, permit_change=True)
    if isinstance(member, Response):
        return member
    return page(request, "password", member, "profile")


@router.post(ROOT + "/password")
async def password_save(request: Request, db=Depends(get_db)):
    member = member_for(request, db, permit_change=True)
    if isinstance(member, Response):
        return member
    form = await validated_form(request)
    old, new = form.get("current", ""), form.get("password", "")
    member_id, generation, hashed = member.id, member.generation, member.password
    ip = request.client.host if request.client else "unknown"
    if not await run_in_threadpool(consume_attempt, db, f"change:{member_id}", ip):
        return fail(request, member, "Слишком много попыток. Попробуйте через 15 минут.", 429)
    if not valid_password(old) or not await run_in_threadpool(auth.verify_password, old, hashed):
        return fail(request, member, "Проверьте текущий пароль.", 400)
    if not valid_password(new) or new == old or new != form.get("repeat"):
        return fail(request, member, "Введите новый пароль из 12 символов или больше (до 72 байт) и повторите его.")
    password = await run_in_threadpool(auth.hash_password, new)
    changed = db.execute(update(Member).where(
        Member.id == member_id, Member.generation == generation, Member.blocked.is_(False), Member.removed.is_(False),
    ).values(password=password, change_password=False, generation=generation + 1))
    if changed.rowcount != 1:
        db.rollback()
        return redirect(ROOT)
    response = redirect()
    await run_in_threadpool(start, response, db, member_id, generation + 1, request.cookies.get(SESSION))
    return response


@router.post(ROOT + "/logout")
async def logout(request: Request, db=Depends(get_db)):
    await validated_form(request)
    response = redirect()
    end(response, request, db)
    return response


@router.get(ROOT + "/manifest.webmanifest")
def manifest():
    return JSONResponse({
        "name": "Sri Lanka 2027", "short_name": "Sri Lanka 2027", "start_url": ROOT, "scope": ROOT,
        "id": ROOT + "/", "display": "standalone", "background_color": "#FAF9F5", "theme_color": "#103B46",
        "icons": [{"src": f"/static/icon-{n}.png", "sizes": f"{n}x{n}", "type": "image/png"} for n in (192, 512)],
    }, media_type="application/manifest+json")


@router.get(ROOT + "/sw.js")
def worker():
    return FileResponse("static/lanka/sw.js", media_type="application/javascript",
                        headers={"Service-Worker-Allowed": ROOT})


@router.get(ROOT + "/item/{entry_id}")
def detail(request: Request, entry_id: int, db=Depends(get_db)):
    member = member_for(request, db)
    if isinstance(member, Response):
        return member
    row = entry_for(db, member, entry_id)
    if row.kind == "announcements" and member.child and not yes(row.data.get("for_children")):
        raise HTTPException(404)
    extra = {}
    if row.kind in {"polls", "excursions"}:
        extra = activities.choice_details(db, member, row)
    elif row.kind == "restaurants":
        extra["favorite"] = db.get(Favorite, (member.id, "restaurant", row.id))
    elif row.kind == "transport" and row.data.get("flight_id"):
        try:
            flight = entry_for(db, member, int(row.data["flight_id"]), "flights")
            if flight.status not in {"confirmed", "booked"}:
                raise ValueError
            departure = datetime.fromisoformat(flight.data["departure"])
            minutes = sum(int(value) for value in (row.data["minutes"], row.data.get("buffer", "0"), flight.data["checkin_minutes"]))
            extra["leave_at"] = (departure - timedelta(minutes=minutes)).astimezone(ZONE)
        except (HTTPException, ValueError, KeyError):
            pass
    related = []
    map_routes = []
    if row.kind == "route":
        if allowed(member, "transport") or member.child:
            map_routes = [transfer for transfer in visible(db, member, "transport")
                          if transfer.day == row.day and transfer.status != "cancelled" and transfer.data.get("waypoints")]
        for ident in row.data.get("place_ids", "").split(","):
            try:
                item = entry_for(db, member, int(ident))
                if item.id != row.id and item.kind in {"places", "hotels", "restaurants", "excursions", "help"}:
                    related.append(item)
            except (ValueError, HTTPException):
                continue
    geo = None
    if row.data.get("lat") and row.data.get("lon"):
        geo = ",".join(row.data[k] for k in ("lat", "lon"))
    map_target = geo or row.data.get("address") or (row.title + ", Sri Lanka" if row.kind in {"places", "hotels", "restaurants"} else None)
    directions = "https://www.google.com/maps/dir/?" + urlencode({"api": 1, "destination": map_target}) if map_target else ""
    return page(request, "detail", member, row.kind, row=row, fields=FIELDS[row.kind], related=related, map_routes=map_routes,
                personal_day=own_day(member, row), directions=directions, yes=yes, **extra)


@router.get(ROOT + "/map")
def map_page(request: Request, selected: int = 0, route: int = 0, db=Depends(get_db)):
    member = member_for(request, db, "map")
    if isinstance(member, Response):
        return member
    markers, routes = [], []
    for row in visible(db, member):
        if row.family_id not in {None, member.family_id} and member.role != "admin":
            continue
        data = row.data
        if row.status == "cancelled":
            continue
        if row.kind == "transport" and (allowed(member, "transport") or member.child) and data.get("waypoints"):
            points = waypoints(data["waypoints"])
            routes.append({"id": row.id, "title": row.title, "points": points, "return": yes(data.get("return")),
                           "color": data.get("color", "excursion")})
        if row.kind not in {"places", "hotels", "restaurants", "excursions", "shopping", "help"} or not allowed(member, row.kind):
            continue
        if not (data.get("lat") and data.get("lon")):
            continue
        category = {"places": data.get("category", "sights"), "shopping": "shops", "help": "hospital"}.get(row.kind, row.kind)
        markers.append({"id": row.id, "title": row.title, "point": coordinates(data["lat"], data["lon"]),
                        "category": category if category in MAP_TYPES else "sights", "number": data.get("map_order"),
                        "address": data.get("address", ""), "image": data.get("image", ""), "credit": data.get("credit", ""),
                        "source": data.get("image_url", ""), "description": row.body[:230],
                        "distance": data.get("distance", ""), "duration": data.get("duration", "")})
    assets = Path(config.BASE_DIR) / "static" / "lanka"
    openlayers = all((assets / f"openlayers-10.11.0.{ext}").is_file() for ext in ("js", "css"))
    return page(request, "map", member, "map", openlayers=openlayers, map_types=MAP_TYPES, directions=DIRECTION_STYLES,
                map_data={"markers": markers, "routes": routes, "selected": selected, "selected_route": route,
                          "tiles": config.env("LANKA_TILE_URL", "https://tile.openstreetmap.org/{z}/{x}/{y}.png")})


@router.get(ROOT + "/{section}")
def section_page(request: Request, section: str, db=Depends(get_db)):
    if section not in NAV or section == "home":
        raise HTTPException(404)
    member = member_for(request, db, section)
    if isinstance(member, Response):
        return member
    rows = visible(db, member, section) if section in KINDS else []
    family = db.get(Family, member.family_id) if member.family_id else None
    private_kind = {"profile": "note", "shopping": "shopping"}.get(section)
    items = db.scalars(select(PersonalItem).where(PersonalItem.member_id == member.id, PersonalItem.kind == private_kind)
                      .order_by(PersonalItem.id.desc())).all() if private_kind else []
    family_members = []
    if section == "families":
        query = select(Member).where(Member.removed.is_(False), Member.family_id.is_not(None))
        if member.role != "admin":
            query = query.where(Member.family_id == member.family_id)
        family_members = db.scalars(query.order_by(Member.family_id, Member.id)).all()
    my_days = [row for row in rows if own_day(member, row)] if section == "route" else []
    other_days = [row for row in rows if row not in my_days] if section == "route" else []
    read = dict(db.execute(select(Favorite.object_id, Favorite.rating).where(
        Favorite.member_id == member.id, Favorite.kind == "announcement",
    )).all()) if section == "announcements" else {}
    ids = set(db.scalars(select(Favorite.object_id).where(
        Favorite.member_id == member.id, Favorite.kind == "restaurant",
    ))) if section == "restaurants" else set()
    return page(request, "section", member, section, rows=rows, family=family, items=items, family_members=family_members,
                my_days=my_days, other_days=other_days, yes=yes, restaurant_favorites=ids, unread=sum(read.get(row.id) != row.version for row in rows) if section == "announcements" else 0)
