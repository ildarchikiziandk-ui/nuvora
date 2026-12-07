import asyncio
import json
from concurrent.futures import ThreadPoolExecutor

import httpx
import pytest

import models
from database import SessionLocal
from deps import env
from services import i18n
from services import content_translation as CT, translation_provider as TP
from tests.conftest import make_client, register

J = {"X-Requested-With": "fetch"}


def post(client, text="Привет, мир!"):
    return client.post("/post/create", data={"content": text}, headers=J).json()["post_id"]


def request(client, kind, object_id, **extra):
    data = dict(kind=kind, object_id=object_id, target="kk", external_consent=True)
    data.update(extra)
    return client.post("/translate/content", json=data)


def configured(monkeypatch, global_daily=10000, user_daily=3000):
    monkeypatch.setattr(TP, "settings", lambda: {"api_key": "mock-key", "folder_id": "", "global_daily": global_daily, "user_daily": user_daily})


def mock_provider(monkeypatch, value="<script>not html</script>"):
    calls = []
    async def translate(text, target, source=None):
        calls.append((text, target))
        return value
    monkeypatch.setattr(TP, "translate_one", translate)
    return calls


def test_new_locales_are_not_advertised_as_complete(monkeypatch, tmp_path):
    # Поставляются проверенные начальные фразы; полные словари требуют API-сборки.
    assert i18n.catalog("kk")["Сохранить"] == "Сақтау"
    assert i18n.catalog("be")["Сохранить"] == "Захаваць"
    monkeypatch.setattr(i18n, "BASE", str(tmp_path))
    i18n.is_ready.cache_clear()
    assert not i18n.is_ready("kk") and not i18n.is_ready("be")
    assert "kk" not in i18n.available()
    assert i18n.pick("kk") == "ru"


@pytest.mark.parametrize("lang,save", [("kk", "Сақтау"), ("be", "Захаваць")])
def test_locale_rendering_and_original_content(alice, monkeypatch, lang, save):
    monkeypatch.setattr(i18n, "is_ready", lambda _: True)
    pid = post(alice, "Сохранить")
    alice.get(f"/lang/{lang}", follow_redirects=False)
    for url in ("/", "/settings", "/register", "/admin/age-reviews", "/privacy"):
        response = alice.get(url)
        assert response.status_code in (200, 303, 403)
        assert "\x01" not in response.text and "{{" not in response.text
    assert f'<html lang="{lang}"' in alice.get("/settings").text
    assert "Сохранить" in alice.get(f"/post/{pid}").text
    assert i18n.phrase("Сохранить", lang) == save
    script = alice.get(f"/i18n/{lang}/static/js/translation.js")
    assert script.status_code == 200
    assert "must-revalidate" in script.headers["cache-control"]


def test_placeholder_reordering():
    from tools.build_ui_catalogs import protect, restore
    original, slots = protect("{} пригласил {} в Nuvora")
    reversed_translation = original.replace("NVPH0000TOKEN", "TEMP").replace("NVPH0001TOKEN", "NVPH0000TOKEN").replace("TEMP", "NVPH0001TOKEN")
    result = restore(reversed_translation, slots)
    assert "{0}" in result and "{1}" in result
    with pytest.raises(ValueError):
        restore("<script>oops</script>" + original, slots)
    with pytest.raises(ValueError):
        restore(original.replace("NVPH0000TOKEN", ""), slots)


def test_indexed_dynamic_translation(monkeypatch):
    monkeypatch.setattr(i18n, "lookup", lambda core, lang: None)
    original = i18n.catalog
    monkeypatch.setattr(i18n, "catalog", lambda lang: {"{} пригласил {}": "{1} · {0}"} if lang == "kk" else original(lang))
    monkeypatch.setattr(i18n, "_patterns", lambda: [(" пригласил ", __import__("re").compile(r"^(.+?) пригласил (.+?)$"), "{} пригласил {}")])
    assert i18n.phrase("Alice пригласил Bob", "kk") == "Bob · Alice"


def test_no_calls_without_auth_permission_or_consent(alice, bob, anon, monkeypatch):
    configured(monkeypatch)
    calls = mock_provider(monkeypatch)
    pid = post(alice)
    assert request(anon, "post", pid).status_code == 401
    assert request(alice, "post", pid, external_consent=False).status_code == 400
    assert request(alice, "post", pid, text="forged").status_code == 422
    assert request(bob, "post", 999999).status_code == 404
    assert calls == []


def test_public_cache_and_provider_output_plain_text(alice, bob, monkeypatch):
    configured(monkeypatch)
    calls = mock_provider(monkeypatch)
    pid = post(alice)
    one = request(alice, "post", pid)
    assert one.status_code == 200
    assert one.json()["translation"] == "<script>not html</script>"
    two = request(bob, "post", pid)
    assert two.status_code == 200 and two.json()["cached"] is True
    assert len(calls) == 1
    assert one.headers["cache-control"] == "private, no-store"
    with SessionLocal() as db:
        assert db.query(models.ContentTranslationCache).count() == 1
        assert db.query(models.TranslationQuota).filter_by(scope="global").one().characters == len("Привет, мир!")


def test_cache_never_grants_access_to_private_post(alice, bob, monkeypatch):
    configured(monkeypatch)
    calls = mock_provider(monkeypatch)
    pid = post(alice)
    assert request(alice, "post", pid).status_code == 200
    with SessionLocal() as db:
        db.get(models.Post, pid).visibility = "followers"
        db.commit()
    assert request(bob, "post", pid).status_code == 404
    assert len(calls) == 1


def test_direct_messages_visible_only_to_participants_not_admin(alice, bob, owner, monkeypatch):
    configured(monkeypatch)
    calls = mock_provider(monkeypatch, "Сәлем")
    alice.post("/messages/send", json={"receiver": "bob", "content": "Привет"}, headers=J)
    with SessionLocal() as db:
        message = db.query(models.Message).filter_by(content_encrypted="").order_by(models.Message.id.desc()).first()
        mid = message.id
    assert request(owner, "message", mid).status_code == 404
    assert request(bob, "message", mid).status_code == 200
    assert calls == [("Привет", "kk")]
    with SessionLocal() as db:
        assert db.query(models.ContentTranslationCache).count() == 0
        db.get(models.Message, mid).deleted_for = db.query(models.User).filter_by(username="bob").one().id
        db.commit()
    assert request(bob, "message", mid).status_code == 404


def test_group_membership_checked(alice, bob, monkeypatch):
    configured(monkeypatch)
    calls = mock_provider(monkeypatch)
    with SessionLocal() as db:
        uid = db.query(models.User).filter_by(username="alice").one().id
        group = models.GroupChat(name="Test", owner_id=uid)
        db.add(group)
        db.flush()
        db.add(models.GroupMember(group_id=group.id, user_id=uid))
        msg = models.GroupMessage(group_id=group.id, sender_id=uid, content="Текст группы")
        db.add(msg)
        db.commit()
        mid = msg.id
    assert request(bob, "group_message", mid).status_code == 404
    assert request(alice, "group_message", mid).status_code == 200
    assert calls == [("Текст группы", "kk")]


def test_source_rechecked_after_provider_reply(alice, monkeypatch):
    configured(monkeypatch)
    pid = post(alice)
    async def changed(text, target, source=None):
        with SessionLocal() as other:
            other.get(models.Post, pid).content = "Уже новый текст"
            other.commit()
        return "Старый перевод"
    monkeypatch.setattr(TP, "translate_one", changed)
    assert request(alice, "post", pid).status_code == 404
    with SessionLocal() as db:
        assert db.query(models.ContentTranslationCache).count() == 0


def test_concurrent_budget_reservations_are_atomic(alice, monkeypatch):
    configured(monkeypatch, global_daily=100, user_daily=100)
    with SessionLocal() as db:
        uid = db.query(models.User).filter_by(username="alice").one().id
    def attempt(_):
        try:
            CT.reserve(uid, 60)
            return True
        except CT.QuotaExceeded:
            return False
    with ThreadPoolExecutor(max_workers=4) as pool:
        assert sum(pool.map(attempt, range(4))) == 1
    with SessionLocal() as db:
        assert {row.characters for row in db.query(models.TranslationQuota)} == {60}


def test_disabled_provider_and_timeout_do_not_retry(alice, monkeypatch):
    configured(monkeypatch)
    pid = post(alice)
    calls = []
    async def failed(text, target, source=None):
        calls.append(text)
        raise TP.TranslationError("provider_unavailable")
    monkeypatch.setattr(TP, "translate_one", failed)
    assert request(alice, "post", pid).status_code == 503
    assert len(calls) == 1
    with SessionLocal() as db:
        assert db.query(models.TranslationQuota).filter_by(scope="global").one().characters > 0


def test_provider_uses_fixed_endpoint_and_server_header(monkeypatch):
    configured(monkeypatch)
    def respond(req):
        assert str(req.url) == TP.ENDPOINT
        assert req.headers["authorization"] == "Api-Key mock-key"
        body = json.loads(req.content)
        assert body["format"] == "PLAIN_TEXT" and body["texts"] == ["Привет"]
        return httpx.Response(200, json={"translations": [{"text": "Сәлем"}]})
    factory = httpx.AsyncClient
    monkeypatch.setattr(TP.httpx, "AsyncClient", lambda **kw: factory(transport=httpx.MockTransport(respond), **kw))
    assert asyncio.run(TP.translate_one("Привет", "kk")) == "Сәлем"


def test_user_values_are_marked_as_notranslate():
    source = '<span>{{ user.name }}</span><p>{{ post.content }}</p><b>{{ "Сохранить" }}</b>'
    result = i18n.protect_user_values(source)
    assert "(user.name)|notr" in result and "(post.content)|notr" in result
    assert '{{ "Сохранить" }}' in result


def test_colliding_profile_name_remains_original(alice, monkeypatch):
    monkeypatch.setattr(i18n, "is_ready", lambda _: True)
    alice.post("/settings/profile", data={"name": "Сохранить", "city": "Москва"})
    alice.get("/lang/be", follow_redirects=False)
    page = alice.get("/profile/alice").text
    assert "Сохранить" in page


def test_session_revoked_during_provider_call(alice, monkeypatch):
    configured(monkeypatch)
    pid = post(alice)
    async def revoked(text, target, source=None):
        with SessionLocal() as other:
            uid = other.query(models.User).filter_by(username="alice").one().id
            other.query(models.UserSession).filter_by(user_id=uid).update({"is_active": False})
            other.commit()
        return "Не показывать"
    monkeypatch.setattr(TP, "translate_one", revoked)
    assert request(alice, "post", pid).status_code == 401


@pytest.mark.parametrize('text', ['Привет, мир!', 'Норм', 'Как дела?', 'Да', 'Спасибо', 'Сегодня отличная погода и я иду гулять.', '123 😂'])
def test_same_language_posts_skip_provider_cache_and_quota(alice, monkeypatch, text):
    configured(monkeypatch)
    calls = mock_provider(monkeypatch)
    monkeypatch.setattr(CT, 'reserve', lambda *args: pytest.fail('Same language must not consume quota'))
    monkeypatch.setattr(CT, 'cache_get', lambda *args: pytest.fail('Old translations must not override original'))
    monkeypatch.setattr(TP, 'is_local', lambda: True)
    pid = post(alice, text)
    result = request(alice, 'post', pid, target='ru').json()
    assert result['ok'] and result['skipped'] and result['translation'] == text
    assert calls == []
    page = alice.get(f'/post/{pid}').text
    assert f'data-translate-id="{pid}"' not in page
    assert f'data-auto-post-id="{pid}"' not in page


@pytest.mark.parametrize('kind', ['message', 'group_message'])
def test_same_language_chat_skips_provider(alice, monkeypatch, kind):
    monkeypatch.setattr(TP, 'is_local', lambda: True)
    monkeypatch.setattr(CT, 'readable', lambda *args: ('Привет! Как дела?', False))
    calls = mock_provider(monkeypatch)
    result = request(alice, kind, 1, target='ru').json()
    assert result['ok'] and result['skipped']
    assert result['translation'] == 'Привет! Как дела?'
    assert calls == []


def test_english_still_translates_into_russian(alice, monkeypatch):
    configured(monkeypatch)
    calls = mock_provider(monkeypatch, 'Привет, как дела?')
    pid = post(alice, 'Hello, how are you?')
    result = request(alice, 'post', pid, target='ru').json()
    assert result['ok'] and result['translation'] == 'Привет, как дела?'
    assert len(calls) == 1
    assert CT.translation_needed('Добры дзень, як справы?', 'ru')
    assert CT.translation_needed('Сәлем! Қалың қалай?', 'ru')


def test_russian_chat_hides_translate_but_english_chat_shows_it(alice, bob):
    alice.post('/messages/send', json={'receiver': 'bob', 'content': 'Привет! Как дела?'}, headers=J)
    page = alice.get('/messages/bob').text
    assert 'data-translate-kind="message"' not in page
    alice.post('/messages/send', json={'receiver': 'bob', 'content': 'Hello, how are you?'}, headers=J)
    assert 'data-translate-kind="message"' in alice.get('/messages/bob').text


def test_formatted_translation_is_escaped_rendered_and_cached(alice, monkeypatch):
    configured(monkeypatch)
    value = '**Bold** __italic__ ~~removed~~ `code` ||hidden||\n<script>alert(1)</script>'
    mock_provider(monkeypatch, value)
    pid = post(alice, '**Привет** __курсив__')
    for _ in range(2):
        data = request(alice, 'post', pid, target='en').json()
        assert data['translation'] == value
        rendered = data['translation_html']
        for markup in ('<b>Bold</b>', '<i>italic</i>', '<s>removed</s>', '<code class="rt-code">code</code>', 'class="spoiler"', '<br>'):
            assert markup in rendered
        assert '<script>' not in rendered
        assert '&lt;script&gt;' in rendered
