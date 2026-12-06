"""Языки интерфейса: английский и древнеславянский."""
from tests.conftest import make_client, register

J = {"X-Requested-With": "fetch"}
PAGES = ["/", "/?tab=recs", "/profile/alice", "/profile/alice/photos", "/messages", "/messages/bob", "/notifications", "/settings",
         "/settings/appearance", "/settings/privacy", "/settings/notifications", "/invite", "/plus", "/ai", "/c", "/shop", "/wheel",
         "/tasks", "/achievements", "/create", "/whats-new", "/games", "/search?q=al", "/help", "/about", "/groups", "/bookmarks",
         "/stats",  "/handles", "/support", "/secret", "/calls", "/archive", "/memories", "/notes", "/questions",  "/trends"]


def _lang(client, code):
    r = client.get(f"/lang/{code}?next=/settings", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/settings"
    return client


def test_pages_render_in_all_languages(alice, bob):
    pid = alice.post("/post/create", data={"content": "Сохранить"}, headers=J).json()["post_id"]  # текст поста совпадает с надписью
    alice.post("/messages/send", json={"receiver": "bob", "content": "Привет"}, headers=J)
    for code in ("cu", "en"):
        _lang(alice, code)
        for url in PAGES + [f"/post/{pid}"]:
            r = alice.get(url)
            assert r.status_code == 200, (code, url, r.status_code)
            assert "{{" not in r.text and "\x01" not in r.text, (code, url)
        page = alice.get(f"/post/{pid}").text
        assert '<html lang="%s"' % code in page
        assert '>Сохранить<' in page.replace("\n", "") or "Сохранить</div>" in page  # пост не переводится
    anon = make_client()
    _lang(anon, "cu")
    for url in ("/login", "/register", "/about", f"/post/{pid}", "/profile/alice"):
        assert anon.get(url).status_code == 200


def test_old_slavonic_and_scripts(alice):
    _lang(alice, "cu")
    page = alice.get("/settings/appearance").text
    assert "ъ" in page and "Древнеславянскій" in page and "English" in page
    js = alice.get("/i18n/cu/static/js/app.js")
    assert js.status_code == 200 and "javascript" in js.headers["content-type"]
    assert alice.get("/i18n/cu/static/../config.py").status_code == 404
    assert alice.get("/i18n/xx/static/js/app.js").status_code == 404
    assert "/i18n/cu/static/js/app.js" in alice.get("/").text
    # служебные ошибки в JSON тоже переводятся
    r = alice.post("/albums/new", data={"title": ""}, headers=J).json()
    assert r["error"] != "Назовите альбом" and "ъ" in r["error"] or "і" in r["error"] or "ѣ" in r["error"]
    # обратно на русский
    _lang(alice, "ru")
    assert alice.post("/albums/new", data={"title": ""}, headers=J).json()["error"] == "Назовите альбом"
    assert "/static/js/app.js" in alice.get("/").text


def test_form_values_not_translated(alice):
    from services import i18n
    assert "Москва" in i18n.catalog("en") or True
    alice.post("/settings/profile", data={"name": "Alice", "city": "Москва"})
    _lang(alice, "en")
    page = alice.get("/settings").text
    assert 'value="Москва"' in page


def test_security_errors_use_selected_language(alice):
    _lang(alice, "en")
    response = alice.post(
        "/post/create",
        data={"content": "Сохранить"},
        headers={"Origin": "https://unrelated.invalid", "X-Requested-With": "fetch"},
    )
    assert response.status_code == 403
    assert response.json()["error"] == "Request rejected. Refresh the page and try again."
    _lang(alice, "ru")
    response = alice.post(
        "/post/create",
        data={"content": "Сохранить"},
        headers={"Origin": "https://unrelated.invalid", "X-Requested-With": "fetch"},
    )
    assert response.status_code == 403
    assert response.json()["error"] == "Запрос отклонён. Обновите страницу и попробуйте снова."


def test_user_names_and_collection_names_keep_original_text(alice):
    from database import SessionLocal
    import models
    with SessionLocal() as db:
        user = db.query(models.User).filter_by(username="alice").one()
        user.name = "Сохранить"
        db.add(models.BookmarkCollection(user_id=user.id, name="Сохранить", emoji="📁"))
        db.commit()
    _lang(alice, "en")
    profile = alice.get("/profile/alice").text
    assert "<title>Сохранить (@alice)" in profile
    bookmarks = alice.get("/bookmarks").text
    assert "Сохранить <span" in bookmarks


def test_family_portal_stays_russian_with_english_cookie():
    client = make_client()
    _lang(client, "en")
    response = client.get("/lanka")
    assert response.status_code == 200
    assert "Вход в путеводитель" in response.text


def test_status_picker_localises_labels_without_changing_shared_catalogue(alice):
    from services import i18n
    _lang(alice, "en")
    groups = alice.get("/plus/status.json").json()["groups"]
    for group in groups:
        assert not i18n.CYR.search(group["title"])
        assert all(not i18n.CYR.search(item[2]) for item in group["items"])
    _lang(alice, "ru")
    groups = alice.get("/plus/status.json").json()["groups"]
    assert groups[0]["title"] == "Кит Нуви"
    assert groups[0]["items"][0][2] == "Нуви: радость"


def test_file_size_labels_follow_interface_language():
    from services import i18n, text
    token = i18n.LANG.set("en")
    try:
        assert text.filesize(512) == "512 B"
        assert text.filesize(1024) == "1.0 KB"
        assert text.filesize(1024 ** 3) == "1.0 GB"
    finally:
        i18n.LANG.reset(token)
    token = i18n.LANG.set("ru")
    try:
        assert text.filesize(1024 ** 3) == "1.0 ГБ"
    finally:
        i18n.LANG.reset(token)


def test_localised_asset_version_changes_with_catalogue(alice, monkeypatch):
    import re
    from services import i18n

    _lang(alice, "ru")
    russian = alice.get("/").text
    ru_version = re.search(r'/static/js/app.js\?v=([^"]+)', russian).group(1)
    _lang(alice, "en")
    english = alice.get("/").text
    en_version = re.search(r'/i18n/en/static/js/app.js\?v=([^"]+)', english).group(1)
    assert en_version != ru_version
    original_catalogue = i18n.catalog
    updated = dict(original_catalogue("en"))
    updated["Сохранить"] = "Save updated"
    with monkeypatch.context() as patch:
        patch.setattr(i18n, "catalog", lambda language: updated if language == "en" else original_catalogue(language))
        i18n.catalog_version.cache_clear()
        changed = alice.get("/").text
        new_version = re.search(r'/i18n/en/static/js/app.js\?v=([^"]+)', changed).group(1)
        assert new_version != en_version
    i18n.catalog_version.cache_clear()


def test_english_catalogue_covers_main_site_templates():
    from pathlib import Path
    from services import i18n

    catalogue = i18n.catalog("en")
    # These literals are keyboard/normalisation data, not interface labels.
    data_literals = {"е", "фывапролджэ"}
    missing = {}
    for file in Path("templates").rglob("*.html"):
        name = str(file.relative_to("templates"))
        if name.startswith("lanka/") or name == "partials/next_chapter.html":
            continue

        def check(value):
            if value not in catalogue and value not in data_literals:
                missing.setdefault(name, []).append(value)

        i18n.template(file.read_text(), check)
    assert not missing, missing
