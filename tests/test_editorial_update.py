"""Deployment must preserve independent production changes before touching files."""
import importlib.util
from pathlib import Path
import pytest

spec = importlib.util.spec_from_file_location('editorial_update', Path(__file__).parents[1] / 'deploy/editorial_update.py')
update = importlib.util.module_from_spec(spec)
spec.loader.exec_module(update)


def test_merge_keeps_independent_server_change():
    base = b'heading\n' + b'unchanged\n' * 12 + b'footer\n'
    current = base.replace(b'heading', b'private heading')
    release = base.replace(b'footer', b'new footer')
    merged = update.merge(current, base, release, 'template')
    assert b'private heading' in merged and b'new footer' in merged


def test_conflict_does_not_choose_over_server():
    with pytest.raises(RuntimeError, match='Файлы сайта не изменены'):
        update.merge(b'server\n', b'base\n', b'release\n', 'template')


def test_link_preserves_custom_template_and_is_idempotent():
    current = b'<head>private head</head><body>server content</body>'
    once = update.insert_link(current, '/static/css/editorial.css')
    assert b'private head' in once and b'server content' in once
    assert update.insert_link(once, '/static/css/editorial.css') == once
    with pytest.raises(RuntimeError):
        update.insert_link(b'missing head', '/style.css')
