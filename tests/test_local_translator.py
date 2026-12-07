"""RPC/границы нагрузки проверяются без скачивания модели и без внешних запросов."""
import asyncio
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import threading
from http.server import ThreadingHTTPServer

import httpx
import pytest

from deploy.local_translator.server import handler, Engine
from services import translation_provider as provider, content_translation as content
from tests.test_translation import configured, post, request, mock_provider


@pytest.fixture
def local_rpc():
    class FakeEngine:
        def translate(self, text, target, source, deadline):
            return text + ':' + target
    server = ThreadingHTTPServer(('127.0.0.1', 0), handler(FakeEngine(), 'test-token'))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f'http://127.0.0.1:{server.server_port}'
    server.shutdown()
    server.server_close()
    thread.join()


def test_local_rpc_auth_and_input_limits(local_rpc):
    with httpx.Client(base_url=local_rpc, trust_env=False) as client:
        assert client.get('/health').json()['ok']
        payload = {'texts': ['Привет'], 'targetLanguageCode': 'kk', 'sourceLanguageCode': 'ru'}
        assert client.post('/translate', json=payload).status_code == 401
        headers = {'Authorization': 'Bearer test-token'}
        assert client.post('/translate', json=payload, headers=headers).json()['translations'][0]['text'] == 'Привет:kk'
        for texts in ([], ['x' * 15001], [''], [4], 'text', ['x'] * 41):
            assert client.post('/translate', json={**payload, 'texts': texts}, headers=headers).status_code == 400
        assert client.post('/translate', content=b'x'*65537, headers=headers).status_code == 400
        assert client.post('/translate', json={**payload, 'sourceLanguageCode': 'no-such-lang'}, headers=headers).status_code == 400


def test_busy_worker_rejects_parallel_request():
    started, release = threading.Event(), threading.Event()
    class Engine:
        def translate(self, *args):
            started.set()
            release.wait(5)
            return 'ok'
    server = ThreadingHTTPServer(('127.0.0.1', 0), handler(Engine(), 'test'))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    url = f'http://127.0.0.1:{server.server_port}/translate'
    def call():
        return httpx.post(url, json={'texts': ['hello'], 'targetLanguageCode': 'ru'}, headers={'Authorization': 'Bearer test'}, trust_env=False)
    try:
        with ThreadPoolExecutor(2) as pool:
            first = pool.submit(call)
            assert started.wait(3)
            assert call().status_code == 503
            release.set()
            assert first.result(timeout=5).status_code == 200
    finally:
        release.set()
        server.shutdown()
        server.server_close()
        thread.join()


def test_chunking_does_not_lose_original_characters():
    engine = Engine.__new__(Engine)
    class Tokenizer:
        def encode(self, text):
            return list(text)
    engine.tokenizer = Tokenizer()
    for text in ('longword'*100, 'Добрый день! '*200, ''):
        chunks = engine.chunk(text)
        assert ''.join(chunks) == text
        assert all(len(part) <= 192 for part in chunks)


def test_protected_catalog_tokens_and_links_stay_exact():
    engine = Engine.__new__(Engine)
    engine.tokenizer = type('Tokenizer', (), {})()
    engine.chunk = lambda text: [text]
    engine.phrase = lambda text, *args: text.upper()
    text = 'Привет NVPH0000TOKEN https://nvra.pro/Case\nпока'
    assert engine.translate(text, 'kk', 'ru', 100) == 'ПРИВЕТ NVPH0000TOKEN https://nvra.pro/Case\nПОКА'


def test_local_adapter_fixed_loopback_and_no_external_fallback(monkeypatch):
    monkeypatch.setattr(provider, 'settings', lambda: {'provider': 'local', 'local_token': 'private-test-token', 'folder_id': ''})
    calls = []
    def respond(req):
        calls.append(str(req.url))
        assert str(req.url) == 'http://127.0.0.1:8092/translate'
        assert req.headers['authorization'] == 'Bearer private-test-token'
        assert json.loads(req.content)['sourceLanguageCode'] == 'ru'
        return httpx.Response(503)
    factory = httpx.AsyncClient
    monkeypatch.setattr(provider.httpx, 'AsyncClient', lambda **kw: factory(transport=httpx.MockTransport(respond), **kw))
    with pytest.raises(provider.TranslationError):
        asyncio.run(provider.translate_one('Привет', 'kk', 'ru'))
    assert len(calls) == 1


def test_local_content_does_not_require_external_consent(alice, monkeypatch):
    configured(monkeypatch)
    original = provider.settings()
    monkeypatch.setattr(provider, 'settings', lambda: {**original, 'provider': 'local', 'local_token': 'test'})
    mock_provider(monkeypatch, 'Сәлем')
    pid = post(alice)
    response = request(alice, 'post', pid, external_consent=False)
    assert response.status_code == 202 and response.json()['pending']
    from services import post_translation
    while post_translation.run_one():
        pass
    response = request(alice, 'post', pid, external_consent=False)
    assert response.status_code == 200
    assert response.json()['provider'] == 'Локальный переводчик Nuvora'
    assert alice.get('/translate/info').json()['local'] is True
    local = content.revision('post', pid, 'Привет', 'kk')
    assert local != content.revision('post', pid, 'Привет', 'kk', 'en')
    monkeypatch.setattr(provider, 'settings', lambda: original)
    assert local != content.revision('post', pid, 'Привет', 'kk')


def test_madlad_detects_same_language_before_inference():
    engine = Engine.__new__(Engine)
    engine.architecture = 'madlad400'
    engine.identifier = type('Identifier', (), {'classify': lambda self, text: ('ru', 1.0)})()
    engine.phrase = lambda *args: pytest.fail('Same-language text must not reach inference')
    assert engine.translate('Привет!', 'ru') == 'Привет!'


def test_provider_preserves_rich_markers_links_and_code(monkeypatch):
    monkeypatch.setattr(provider, 'settings', lambda: {'provider': 'local', 'local_token': 'test-token', 'folder_id': ''})
    original = '**Привет** __курсив__ ~~старое~~ ||секрет|| `a < b` https://nvra.pro/x @rubl'
    def respond(req):
        protected = json.loads(req.content)['texts'][0]
        assert '**' not in protected and '__' not in protected and 'https://' not in protected
        assert 'NVPH0000TOKEN' in protected
        return httpx.Response(200, json={'translations':[{'text':protected.replace('Привет','Hello')}]})
    factory = httpx.AsyncClient
    monkeypatch.setattr(provider.httpx, 'AsyncClient', lambda **kw: factory(transport=httpx.MockTransport(respond), **kw))
    assert asyncio.run(provider.translate_one(original, 'en', 'ru')) == original.replace('Привет','Hello')
    protected, slots = provider.protect_formatting('NVPH0000TOKEN **Привет**')
    assert provider.restore_formatting(protected, slots) == 'NVPH0000TOKEN **Привет**'
    with pytest.raises(provider.TranslationError):
        provider.restore_formatting('Missing markers', slots)
