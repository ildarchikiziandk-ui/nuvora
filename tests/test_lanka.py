import json
import re

from database import SessionLocal
from packs.lanka.models import Entry, Member, PrivateFile
from tests.conftest import make_client, png_bytes


TEMPORARY = "fixture-Lanka-Temp"
PERMANENT = "fixture-Lanka-New"
START = "2031-02-10"
END = "2031-02-24"


def csrf(client, source):
    response = client.get(source)
    assert response.status_code == 200
    return re.search(r'name="csrf" value="([^"]+)"', response.text).group(1)


def post(client, source, url, data, files=None):
    data = {"csrf": csrf(client, source), **data}
    return client.post(url, data=data, files=files, follow_redirects=False)


def login(client, login, password=PERMANENT):
    return post(client, "/lanka", "/lanka/login", {"login": login, "password": password})


def change_password(client, new=PERMANENT):
    return post(client, "/lanka/password", "/lanka/password",
                {"current": TEMPORARY, "password": new, "repeat": new})


def bootstrap(owner):
    assert post(owner, "/admin/lanka", "/admin/lanka", {
        "name": "First admin", "login": "guide-admin", "password": TEMPORARY, "starts": START, "ends": END,
    }).status_code == 303
    administrator = make_client()
    result = login(administrator, "guide-admin", TEMPORARY)
    assert result.status_code == 303 and result.headers["location"] == "/lanka/password"
    assert "HttpOnly" in result.headers["set-cookie"]
    assert "SameSite=strict" in result.headers["set-cookie"]
    assert "Max-Age=2592000" in result.headers["set-cookie"]
    blocked = administrator.get("/lanka/api/route/1")
    assert blocked.status_code == 403
    changed = change_password(administrator)
    assert changed.status_code == 303
    assert "Max-Age=2592000" in changed.headers["set-cookie"]
    return administrator


def import_itinerary(admin, extra=()):
    payload = {
        "trip": {"starts": START, "ends": END},
        "families": [{"key": key, "name": f"Family {key}", "starts": START, "ends": end,
                      "nightly": "10000", "scenarios": "1000,2000,3000"}
                     for key, end in [("A", END), ("B", "2031-02-20")]],
        "entries": [
            {"key": "public", "kind": "route", "title": "Shared day", "day": START},
            {"key": "split", "kind": "route", "title": "Other group departure", "day": "2031-02-20", "exclude_families": ["A"]},
            {"key": "late", "kind": "route", "title": "Family A extension", "day": END, "family": "A"},
            {"key": "exc", "kind": "excursions", "title": "A shared outing", "day": START},
            {"kind": "polls", "title": "Choose a meal", "fields": {"options": "Option A\nOption B", "multiple": "да"}},
            *extra,
        ],
    }
    result = post(admin, "/lanka/admin", "/lanka/admin/import", {}, {"data": ("sample.json", json.dumps(payload))})
    assert result.status_code == 303, result.text
    with SessionLocal() as db:
        return {entry.title: entry.id for entry in db.query(Entry)}


def add_member(admin, username, family=1, role="adult", ends=END, disabled=None):
    data = {"login": username, "name": username.title(), "role": role, "family_id": family,
            "starts": START, "ends": ends, "password": TEMPORARY}
    if disabled:
        data["disabled"] = disabled
    result = post(admin, "/lanka/admin/members", "/lanka/admin/members/save", data)
    assert result.status_code == 303, result.text
    client = make_client()
    assert login(client, username, TEMPORARY).status_code == 303
    assert change_password(client).status_code == 303
    return client


def test_private_entrypoints_and_throttling(anon, alice):
    assert "Вход в путеводитель" in anon.get("/lanka").text
    response = anon.get("/lanka")
    assert "private, no-store" == response.headers["cache-control"]
    assert "noindex" in response.headers["x-robots-tag"]
    assert alice.get("/lanka/map", follow_redirects=False).headers["location"] == "/lanka"
    assert anon.get("/lanka/files/1").status_code == 401
    assert anon.get("/lanka/api/route/1").status_code == 401
    assert anon.get("/lanka/admin/members", follow_redirects=False).status_code == 303
    assert anon.post("/lanka/login", data={"login": "bad", "password": TEMPORARY}).status_code == 403
    for _ in range(8):
        assert login(anon, "unknown").status_code == 401
    assert login(anon, "unknown").status_code == 429
    assert not anon.cookies.get("lanka-session")


def test_separated_families_finance_documents_and_revocation(owner, anon):
    admin = bootstrap(owner)
    ids = import_itinerary(admin)
    adult = add_member(admin, "family-a")
    other = add_member(admin, "family-b", family=2, ends="2031-02-20")
    child = add_member(admin, "kid-a", role="child")
    response = adult.get("/lanka/route").text
    assert "Other group departure" in response.split("Другие дни и семейные планы")[1]
    assert "Family A extension" in other.get("/lanka/route").text.split("Другие дни и семейные планы")[1]
    assert child.get("/lanka/budget").status_code == 404
    assert child.get("/lanka/documents").status_code == 404
    assert other.get("/lanka/admin").status_code == 404

    budget = {"title": "Private dinner A", "day": START, "amount": "321.22", "currency": "RUB", "category": "Питание"}
    assert post(adult, "/lanka/budget", "/lanka/budget", budget).status_code == 303
    assert "Private dinner A" in adult.get("/lanka/budget").text
    assert "Private dinner A" not in other.get("/lanka/budget").text
    assert "Private dinner A" in admin.get("/lanka/budget").text
    r = post(adult, "/lanka/documents", "/lanka/files/upload/document", {"title": "Fixture boarding pass"},
             {"file": ("sample.png", png_bytes(), "image/png")})
    assert r.status_code == 303, r.text
    with SessionLocal() as db:
        row = db.query(PrivateFile).one()
        ident = row.id
        assert not row.encrypted.startswith(b"RIFF")
        target = db.query(Member).filter_by(login="family-a").one().id
    assert adult.get(f"/lanka/files/{ident}").content.startswith(b"RIFF")
    assert anon.get(f"/lanka/files/{ident}").status_code == 401
    assert other.get(f"/lanka/files/{ident}").status_code == 404
    assert child.get(f"/lanka/files/{ident}").status_code == 404
    assert post(admin, "/lanka/admin/members", "/lanka/admin/members/save", {"member_id": target, "operation": "block"}).status_code == 303
    assert adult.get("/lanka/profile", follow_redirects=False).headers["location"] == "/lanka"
    assert login(adult, "family-a").status_code == 401
    assert post(admin, "/lanka/admin/members", "/lanka/admin/members/save", {"member_id": target, "operation": "unblock"}).status_code == 303
    assert post(admin, "/lanka/admin/members", "/lanka/admin/members/save", {"member_id": target, "operation": "reset", "password": TEMPORARY}).status_code == 303
    assert login(adult, "family-a").status_code == 401
    assert login(adult, "family-a", TEMPORARY).headers["location"] == "/lanka/password"
    assert ids["Shared day"] > 0


def test_editor_workflow_poll_rsvp_and_money(owner):
    admin = bootstrap(owner)
    ids = import_itinerary(admin)
    organizer = add_member(admin, "organizer", role="organizer")
    adult = add_member(admin, "family-a")
    other = add_member(admin, "family-b", family=2, ends="2031-02-20")
    trip_id = ids["Shared day"]
    edit_url = f"/lanka/admin/edit/route/{trip_id}"
    with SessionLocal() as db:
        version = db.get(Entry, trip_id).version
        payer_id = db.query(Member).filter_by(login="family-a").one().id
    data = {"version": version, "title": "Changed day", "status": "confirmed", "day": START}
    assert post(organizer, edit_url, edit_url, {**data, "operation": "draft"}).status_code == 303
    assert "Shared day" in adult.get("/lanka/route").text
    assert "Changed day" not in adult.get("/lanka/route").text
    assert post(organizer, edit_url, edit_url, {**data, "version": version + 1, "operation": "publish"}).status_code == 303
    assert "Changed day" in adult.get("/lanka/route").text
    assert adult.get(edit_url).status_code == 404
    exc = ids["A shared outing"]
    assert post(adult, f"/lanka/item/{exc}", f"/lanka/choice/{exc}", {"value": "yes"}).status_code == 303
    assert post(other, f"/lanka/item/{exc}", f"/lanka/choice/{exc}", {"value": "maybe"}).status_code == 303
    poll = ids["Choose a meal"]
    assert post(adult, f"/lanka/item/{poll}", f"/lanka/choice/{poll}", {"value": "Option A"}).status_code == 303
    assert "Проголосовало: 1" in other.get(f"/lanka/item/{poll}").text
    result = post(admin, "/lanka/budget", "/lanka/budget", {
        "title": "Excursion share", "day": START, "amount": "320.55", "currency": "RUB", "category": "Экскурсии",
        "mode": "people", "excursion_id": exc, "payer_id": payer_id,
    })
    assert result.status_code == 303, result.text
    assert "Excursion share" in adult.get("/lanka/budget").text
    assert "Excursion share" not in other.get("/lanka/budget").text


def test_gallery_and_map_payload(owner, anon, monkeypatch):
    admin = bootstrap(owner)
    ids = import_itinerary(admin, [
        {"kind": "places", "title": "Fixture marker", "fields": {"lat": "6.05", "lon": "80.2"}},
        {"kind": "transport", "title": "Fixture road", "fields": {"waypoints": "6.05,80.2;6.1,80.3", "return": "да"}},
    ])
    adult = add_member(admin, "family-a")
    other = add_member(admin, "family-b", family=2, ends="2031-02-20")
    assert "Fixture marker" in adult.get("/lanka/map").text
    assert "Fixture marker" not in anon.get("/lanka/map").text
    calls = []

    def fixture_geometry(points, mode, hour):
        calls.append(points)
        return {"geometry": {"type": "LineString", "coordinates": [[80.3, 6.1], [80.2, 6.05]]},
                "distance": 900, "duration": 120}

    monkeypatch.setattr("packs.lanka.providers.road_geometry", fixture_geometry)
    route = adult.get(f"/lanka/api/route/{ids['Fixture road']}?back=true")
    assert route.json()["duration"] == 120
    assert calls == [((6.1, 80.3), (6.05, 80.2))]
    photo = post(adult, "/lanka/gallery", "/lanka/files/upload/photo", {"title": "Personal photo", "personal": "1"},
                 {"file": ("photo.png", png_bytes(), "image/png")})
    assert photo.status_code == 303, photo.text
    with SessionLocal() as db:
        ident = db.query(PrivateFile).one().id
    assert "Personal photo" in adult.get(f"/lanka/photo/{ident}").text
    assert other.get(f"/lanka/files/{ident}").status_code == 404
    assert "Personal photo" not in other.get("/lanka/gallery").text
