import io
from types import SimpleNamespace

from PIL import Image
import pytest
from packs.appearance import COLORS, clean, contrast, palette, user_palette, style_vars


@pytest.mark.parametrize('color', [*COLORS, '#ffffff', '#000000', '#777777', '#ffed00'])
def test_colour_contrast_in_both_themes(color):
    p = palette(color)
    assert contrast(color, p['on']) >= 4.5
    assert contrast(p['light'], '#fbf7f1') >= 4.5
    assert contrast(p['dark'], '#26211d') >= 4.5


def test_invalid_stored_colour_never_enters_css():
    for value in ['red', '#fff', '#2563eb;}</style><script>alert(1)</script>', '#ff0000\n', None]:
        assert clean(value) == ''
        assert user_palette(SimpleNamespace(accent_color=value)) == {}
        assert style_vars(SimpleNamespace(accent_color=value)) == ''


def test_accent_is_account_scoped_and_reset_restores_default(alice, bob):
    before = alice.get('/').text
    assert 'id="nv-accent-vars"' not in before
    result = alice.post('/settings/appearance', data={'theme': 'light', 'font_size': 'medium', 'accent_color': '#2563eb'})
    assert result.status_code == 200 and 'Цвет всего приложения' in result.text
    home = alice.get('/').text
    assert 'id="nv-accent-vars"' in home and '--nv-color:#2563eb' in home
    assert 'editorial.css' not in home
    assert 'id="nv-accent-vars"' not in bob.get('/').text
    assert '--nv-color:#2563eb' in alice.get('/find').text
    settings = alice.get('/settings?section=appearance').text
    assert '/appearance/brand/mark/2563eb.svg' in settings
    assert '/appearance/brand/icon/2563eb.png' in settings
    alice.post('/settings/appearance', data={'theme': 'light', 'accent_color': ''})
    assert 'id="nv-accent-vars"' not in alice.get('/').text


@pytest.mark.parametrize('color', list(COLORS))
def test_logo_and_icon_variants_are_real_images(anon, color):
    value = color[1:]
    logo = anon.get(f'/appearance/brand/mark/{value}.svg')
    assert logo.status_code == 200 and logo.headers['content-type'].startswith('image/svg+xml')
    assert f'fill="{color}"' in logo.text and 'data:image/png;base64,' in logo.text
    icon = anon.get(f'/appearance/brand/icon/{value}.png')
    assert icon.status_code == 200 and icon.headers['content-type'] == 'image/png'
    with Image.open(io.BytesIO(icon.content)) as image:
        assert image.size == (512, 512)
        assert image.getpixel((0, 0)) == tuple(int(color[i:i + 2], 16) for i in (1, 3, 5))
    assert anon.get('/appearance/brand/mark/not-a-color.svg').status_code == 404


def test_update_restores_layout_without_overwriting_private_server_edits():
    import importlib.util
    from pathlib import Path
    spec = importlib.util.spec_from_file_location('accent_update', Path(__file__).parents[1] / 'deploy/accent_update.py')
    update = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(update)
    current = b'<head>private head<link rel="stylesheet" href="/static/css/editorial.css?v=20261204-1"></head><body>server-only changes</body>'
    patched = update.patch_template('templates/base.html', current)
    assert b'editorial.css' not in patched and update.HEAD in patched
    assert b'private head' in patched and b'server-only changes' in patched
    assert update.patch_template('templates/base.html', patched) == patched
    assert update.patch_template('templates/home.html', b'private server home', b'new home', b'old home') == b'private server home'
    assert update.patch_template('templates/home.html', b'new home', b'new home', b'old home') == b'old home'
