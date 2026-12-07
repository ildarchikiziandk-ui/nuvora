"""Build every Nuvora logo size from the approved transparent mark.
Run from the repository root: python tools/build_brand.py
"""
from pathlib import Path
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
INK = '#805337'
CREAM = '#f4ede3'


def build():
    source = Image.open(ROOT / 'static/brand/nuvora-mark.png').convert('RGBA')

    def mark(size, color=INK):
        alpha = source.getchannel('A').resize((size, size), Image.Resampling.LANCZOS)
        image = Image.new('RGBA', (size, size), color)
        image.putalpha(alpha)
        return image

    def icon(size, dark=False, round_icon=False):
        bg = '#241e1a' if dark else CREAM
        image = Image.new('RGBA', (size, size), bg)
        logo = mark(round(size * .82), CREAM if dark else INK)
        image.alpha_composite(logo, ((size-logo.width)//2, (size-logo.height)//2))
        if round_icon:
            from PIL import ImageDraw
            mask = Image.new('L', image.size)
            ImageDraw.Draw(mask).ellipse((0, 0, size-1, size-1), fill=255)
            image.putalpha(mask)
        return image

    def save(image, name):
        image.save(ROOT / name, optimize=True)

    for size in (64, 180, 192, 512):
        save(icon(size), f'static/brand/nuvora-icon-{size}.png')
    for name, size in [('favicon',64), ('icon-192',192), ('icon-512',512)]:
        save(icon(size), f'static/{name}.png')
    for name, size in [('logo-180',180), ('logo-1024',1024), ('logo-warm',1024), ('logo-dark',1024), ('logo-mono',1024)]:
        image = icon(size, dark=name=='logo-dark')
        if name=='logo-mono':
            image=Image.new('RGBA',(size,size),'white'); image.alpha_composite(mark(size,'black'))
        save(image, f'static/brand/{name}.png')
        if name in ("logo-dark", "logo-warm", "logo-mono"):
            save(image, f'static/brand/{name.replace("logo-", "nuvora-")}.png')
    for name, color, size in [('warm',INK,256),('white','#ffffff',1024),('black','#000000',1024)]:
        save(mark(size,color), f'static/brand/logo-mark-{name}.png')
        if name != "warm":
            save(mark(size,color), f'static/brand/nuvora-mark-{name}.png')
    for name in ('ny','mom'):
        save(mark(512),f'static/brand/season/logo-{name}.png')
    save(mark(1024), 'tools/seasons/mark.png')
    (ROOT/'static/logo.svg').write_bytes((ROOT/'static/brand/nuvora.svg').read_bytes())
    from PIL import ImageDraw
    badge = Image.new('RGBA', (96,96))
    draw = ImageDraw.Draw(badge)
    draw.rounded_rectangle((1,1,94,94), radius=25, fill='#b7552e', outline='#805337', width=2)
    draw.rounded_rectangle((7,7,88,88), radius=19, outline='#f4ede3', width=2)
    badge.alpha_composite(mark(70, '#ffffff'), (13,13))
    save(badge, 'static/brand/team-badge.png')
    save(badge, 'static/brand/nuvora-team-badge.png')
    for directory, size in [('mdpi',48),('hdpi',72),('xhdpi',96),('xxhdpi',144),('xxxhdpi',192)]:
        for suffix in ('','_round'):
            save(icon(size,round_icon=bool(suffix)),f'android/app/src/main/res/mipmap-{directory}/ic_launcher{suffix}.png')
    save(icon(128),'android/app/src/main/res/drawable/nuvora_browser.png')
    import xml.etree.ElementTree as ET
    paths = [node.attrib['d'] for node in ET.parse(ROOT/'static/brand/nuvora.svg').iter() if node.tag.endswith('path')]
    eye = ' M138.7 53 a4.7 4.7 0 1 0 -9.4 0 a4.7 4.7 0 1 0 9.4 0 Z'
    vector = ('<vector xmlns:android="http://schemas.android.com/apk/res/android" android:width="24dp" android:height="24dp" android:viewportWidth="160" android:viewportHeight="160">'
              '<group android:translateY="25"><path android:fillColor="#FFFFFFFF" android:fillType="evenOdd" android:pathData="'+paths[0]+eye+'"/>'
              '<path android:fillColor="#FFFFFFFF" android:pathData="'+paths[1]+'"/></group></vector>\n')
    (ROOT/'android/app/src/main/res/drawable/ic_stat.xml').write_text(vector)



if __name__ == '__main__':
    build()
