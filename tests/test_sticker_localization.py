import json
from pathlib import Path

from PIL import Image

from packs.v3 import stickers
from tests.test_pack_v3 import friends

J = {'X-Requested-With': 'fetch'}


def test_english_picker_translates_names_and_selects_english_art(alice):
    alice.get('/lang/en?next=/messages', follow_redirects=False)
    response = alice.get('/v3/stickers')
    data = response.json()
    assert len(data['packs']) == 8
    assert sum(len(pack['stickers']) for pack in data['packs']) == 91
    for pack in data['packs']:
        assert pack['title'].isascii()
        for item in pack['stickers']:
            assert item['id'].startswith('en-')
            assert '/stickers/en/' in item['url']
            assert not any('А' <= c <= 'я' or c in 'Ёё' for c in item['name'])
    assert 'no-store' in response.headers['cache-control']
    alice.get('/lang/ru?next=/messages', follow_redirects=False)
    pack = alice.get('/v3/stickers').json()['packs'][0]
    assert pack['title'] == 'Кит Нуви'
    assert pack['stickers'][0]['id'] == 'privet'
    assert pack['stickers'][0]['url'] == '/static/stickers/nuvi/privet.webp'


def test_sent_sticker_uses_recipient_interface_language(alice, bob):
    friends(alice, bob)
    for key in ('privet', 'en-privet'):
        result = alice.post('/messages/send', json={'receiver': 'bob', 'content': f'[[v3:st:{key}]]'}, headers=J)
        assert result.json()['ok']
    for language in ('ru', 'en'):
        bob.get(f'/lang/{language}?next=/messages', follow_redirects=False)
        html = bob.get('/messages/alice').text
        expected='/static/stickers/en/nuvi/privet.webp' if language=='en' else '/static/stickers/nuvi/privet.webp'
        other='/static/stickers/nuvi/privet.webp' if language=='en' else '/static/stickers/en/nuvi/privet.webp'
        assert expected in html and other not in html
    assert alice.post('/messages/send', json={'receiver':'bob','content':'[[v3:st:en-nope]]'}, headers=J).status_code == 400


def test_disabled_pack_blocks_both_language_variants(monkeypatch):
    original = stickers.site.get
    monkeypatch.setattr(stickers.site, 'get', lambda key: ['nuvi'] if key == 'sticker_packs_off' else original(key))
    assert not stickers.allowed_text('[[v3:st:privet]]')
    assert not stickers.allowed_text('[[v3:st:en-privet]]')
    assert stickers.from_marker('[[v3:st:en-privet]]') == 'en-privet'
    assert 'nuvi' not in [pack['id'] for pack in stickers.picker()]


def test_every_english_sticker_has_transparent_artwork():
    root = Path(__file__).resolve().parents[1]
    assert len(stickers.EN_IDS) == 91
    for key in stickers.EN_IDS:
        path = root / stickers.url(key,'en').lstrip('/')
        with Image.open(path) as image:
            assert image.size == (320,320)
            assert image.mode == 'RGBA'
            assert image.getchannel('A').getextrema() == (0,255)
            assert image.getbbox() is not None


def test_english_sticker_sends_in_group_chat(alice, bob):
    friends(alice, bob)
    response = alice.post('/groups/create', data={'name':'Team','members':'bob'}, follow_redirects=False)
    group_id = int(response.headers['location'].rstrip('/').split('/')[-1])
    result = alice.post(f'/groups/{group_id}/send', data={'content':'[[v3:st:en-privet]]'}, headers=J)
    assert result.json()['ok']
    assert '/static/stickers/nuvi/privet.webp' in bob.get(f'/groups/{group_id}').text
    bob.get('/lang/en?next=/messages',follow_redirects=False)
    assert '/static/stickers/en/nuvi/privet.webp' in bob.get(f'/groups/{group_id}').text
