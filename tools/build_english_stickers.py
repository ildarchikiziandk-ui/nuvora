"""Render English sticker artwork from the original SVG drawings, keeping RU files intact.
Requires Pillow, Node and Playwright (set NODE_PATH when installed outside the project).
"""
import argparse
import json
from pathlib import Path
import re
import shutil
import subprocess
import xml.etree.ElementTree as ET

from PIL import Image
import stickers_gen as nuvi
import stickers_more as more
import stickers_new as newer

ROOT = Path(__file__).resolve().parents[1]


def prepare(work):
    ET.register_namespace('', 'http://www.w3.org/2000/svg')
    dictionary = json.loads((ROOT / 'i18n/stickers_en.json').read_text())
    packs = [('nuvi', [(key, title, svg) for key, title, _, svg in nuvi.STICKERS])]
    packs += [(pack, items) for pack, _, items in more.PACKS + newer.PACKS]
    items, manifest = [], []
    for pack, stickers in packs:
        for key, title, drawing in stickers:
            root = ET.fromstring('<svg xmlns="http://www.w3.org/2000/svg">' + drawing + '</svg>')
            for node in root.iter():
                if node.tag.endswith('text') and re.search('[А-Яа-яЁё]', node.text or ''):
                    node.text = dictionary['labels'][node.text]
            svg = ''.join(ET.tostring(child, encoding='unicode') for child in root)
            if any(re.search('[А-Яа-яЁё]', node.text or '') for node in root.iter() if node.tag.endswith('text')):
                raise ValueError('Untranslated sticker caption: ' + key)
            items.append((key, dictionary['labels'][title], '', svg))
            manifest.append({'pack': pack, 'id': key})
    # Reuse the original font, outline, transparent canvas and illustration layout.
    original = nuvi.STICKERS
    try:
        nuvi.STICKERS = items
        page = nuvi.page()
    finally:
        nuvi.STICKERS = original
    work.mkdir(parents=True, exist_ok=True)
    (work / 'page.html').write_text(page)
    (work / 'ids.json').write_text(json.dumps(manifest))
    for part, file in [('c', 'cyrillic'), ('l', 'latin')]:
        shutil.copy2(ROOT / f'static/fonts/unbounded-{file}-wght-normal.woff2', work / f'unb-{part}.woff2')
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--work', type=Path, default=Path('/tmp/nuvora-english-stickers'))
    args = parser.parse_args()
    work = args.work.resolve()
    manifest = prepare(work)
    script = r"""
const {chromium}=require('playwright');
(async()=>{
const browser=await chromium.launch({executablePath:process.env.CHROMIUM || undefined,headless:true,args:['--no-sandbox','--disable-dev-shm-usage']});
const page=await browser.newPage({viewport:{width:600,height:600}});
await page.goto(process.argv[3]+'/page.html');await page.evaluate(()=>document.fonts.ready);
const fitted=await page.evaluate(()=>{let n=0;for(const t of document.querySelectorAll('text')){const width=t.getBBox().width;if(width>420){t.setAttribute('font-size',String(Number(t.getAttribute('font-size'))*420/width));n++}}return n});
for(const {id} of require(process.argv[2]+'/ids.json'))await page.locator('#'+id).screenshot({path:process.argv[2]+'/'+id+'.png',omitBackground:true});
console.log('Rendered English stickers; fitted long captions:',fitted);await browser.close();
})().catch(error=>{console.error(error);process.exit(1)});
"""
    (work / 'render.cjs').write_text(script)
    from functools import partial
    from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
    import threading
    class QuietHandler(SimpleHTTPRequestHandler):
        def log_message(self, *args):
            pass
    server = ThreadingHTTPServer(('127.0.0.1', 0), partial(QuietHandler, directory=str(work)))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        subprocess.run(['node', str(work / 'render.cjs'), str(work), f'http://127.0.0.1:{server.server_port}'], check=True)
    finally:
        server.shutdown()
        server.server_close()
        thread.join()

    for item in manifest:
        target = ROOT / 'static/stickers/en' / item['pack'] / (item['id'] + '.webp')
        target.parent.mkdir(parents=True, exist_ok=True)
        with Image.open(work / (item['id'] + '.png')) as image:
            if image.convert('RGBA').getchannel('A').getextrema()[1] == 0:
                raise ValueError('Empty sticker rendering: ' + item['id'])
            image.resize((320,320), Image.Resampling.LANCZOS).save(target, 'WEBP', quality=88, method=6)
    print('English sticker images:', len(manifest))


if __name__ == '__main__':
    main()
