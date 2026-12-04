"""One user accent for the existing interface, without changing its layout."""
import base64
from functools import lru_cache
import io
from pathlib import Path
import re

from fastapi import APIRouter, HTTPException
from fastapi.responses import Response
from markupsafe import Markup
from PIL import Image, ImageOps

router = APIRouter()
CSS = ['packs/appearance/accent.css']
JS = ['packs/appearance/accent.js']
SLOTS = {'settings_bottom': 'packs/appearance/settings.html'}
COLORS = {'#2563eb': 'Синий', '#0d9488': 'Бирюзовый', '#16a34a': 'Зелёный', '#ca8a04': 'Золотой',
          '#dc2626': 'Красный', '#9333ea': 'Фиолетовый', '#475569': 'Графитовый',
          '#ec4899': 'Розовый', '#f97316': 'Оранжевый', '#06b6d4': 'Голубой', '#8b5cf6': 'Лавандовый',
          '#84cc16': 'Лаймовый', '#e11d48': 'Малиновый', '#0ea5e9': 'Небесный', '#a16207': 'Бронзовый'}
ROOT = Path(__file__).resolve().parents[2]


def clean(value):
    return value.lower() if isinstance(value, str) and re.fullmatch(r'#[0-9a-fA-F]{6}', value) else ''


def rgb(color):
    return tuple(int(color[i:i + 2], 16) for i in (1, 3, 5))


def luminance(color):
    values = [c / 255 for c in rgb(color)]
    values = [v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4 for v in values]
    return sum(a * b for a, b in zip(values, (.2126, .7152, .0722)))


def contrast(a, b):
    hi, lo = sorted((luminance(a), luminance(b)), reverse=True)
    return (hi + .05) / (lo + .05)


def mix(color, other, amount):
    return '#' + ''.join(f'{round(a * (1 - amount) + b * amount):02x}' for a, b in zip(rgb(color), rgb(other)))


def readable(color, background, target):
    for i in range(101):
        candidate = mix(color, target, i / 100)
        if contrast(candidate, background) >= 4.5:
            return candidate
    return target


@lru_cache(maxsize=64)
def palette(color):
    color = clean(color)
    if not color:
        return {}
    return {'color': color, 'on': '#ffffff' if contrast(color, '#ffffff') >= 4.5 else '#000000',
            'light': readable(color, '#fbf7f1', '#000000'),
            'dark': readable(color, '#26211d', '#ffffff')}


def user_palette(user):
    return palette(clean(getattr(user, 'accent_color', '')))


def style_vars(user):
    p = user_palette(user)
    if not p:
        return ''
    # Only strictly validated hex colours, never raw profile input, enter CSS.
    return Markup(':root{' + ';'.join(f'--nv-{k}:{v}' for k, v in p.items()) + '}')


@lru_cache(maxsize=1)
def mark_bytes():
    return (ROOT / 'static/brand/logo-mark-warm.png').read_bytes()


@lru_cache(maxsize=64)
def logo_svg(color):
    image = base64.b64encode(mark_bytes()).decode('ascii')
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="256" height="256" viewBox="0 0 256 256">'
            f'<title>Nuvora</title><defs><mask id="m" mask-type="alpha">'
            f'<image width="256" height="256" href="data:image/png;base64,{image}"/></mask></defs>'
            f'<rect width="256" height="256" fill="{color}" mask="url(#m)"/></svg>').encode()


@lru_cache(maxsize=64)
def icon_png(color):
    background = Image.new('RGBA', (512, 512), color)
    with Image.open(io.BytesIO(mark_bytes())) as source:
        mask = ImageOps.contain(source.convert('RGBA'), (390, 390), Image.Resampling.LANCZOS).getchannel('A')
    ink = Image.new('RGBA', mask.size, palette(color)['on'])
    background.paste(ink, ((512 - mask.width) // 2, (512 - mask.height) // 2), mask)
    result = io.BytesIO()
    background.convert('RGB').save(result, format='PNG', optimize=True)
    return result.getvalue()


@router.get('/appearance/brand/{kind}/{value}')
def brand_asset(kind: str, value: str):
    expected = '.svg' if kind == 'mark' else '.png' if kind == 'icon' else None
    if not expected or not value.endswith(expected):
        raise HTTPException(404)
    color = clean('#' + value[:-len(expected)])
    if not color:
        raise HTTPException(404)
    return Response(logo_svg(color) if kind == 'mark' else icon_png(color),
                    media_type='image/svg+xml' if kind == 'mark' else 'image/png',
                    headers={'Cache-Control': 'public, max-age=86400', 'X-Content-Type-Options': 'nosniff'})


GLOBALS = {'nv_accent_palette': user_palette, 'nv_accent_style': style_vars,
           'nv_accent_name': lambda color: COLORS.get(clean(color), 'Свой цвет')}
