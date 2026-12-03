"""Локально устанавливает OpenLayers 10.11.0 и переключает только карту Lanka."""
from datetime import datetime
import http.client
import io
import os
from pathlib import Path
import pwd
import re
import shutil
import socket
import subprocess
import sys
import time
import urllib.request
import zipfile

VERSION = '10.11.0'
URL = f'https://github.com/openlayers/openlayers/releases/download/v{VERSION}/v{VERSION}-package.zip'


def bundle(raw):
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        names = z.namelist()
        js = [n for n in names if n == 'dist/ol.js' or n.endswith('/dist/ol.js')]
        if not js:
            js = [n for n in names if Path(n).name == 'ol.js' and z.getinfo(n).file_size > 100000]
        css = [n for n in names if Path(n).name == 'ol.css']
        license = [n for n in names if Path(n).name in ('LICENSE.md', 'LICENSE.txt', 'LICENSE')]
        if len(js) != 1 or not css or not license:
            raise ValueError('Неожиданный состав официального пакета. Сайт не изменён.')
        selected = {'openlayers-'+VERSION+'.js': js[0], 'openlayers-'+VERSION+'.css': min(css, key=len), 'OpenLayers-LICENSE.txt': min(license, key=len)}
        if any(z.getinfo(n).file_size > 16*1024*1024 for n in selected.values()):
            raise ValueError('Неожиданный размер библиотеки.')
        return {name:z.read(original) for name,original in selected.items()}


def main():
    if os.geteuid() != 0 or socket.gethostname().split('.')[0] != 'mtdcxvxamn':
        raise SystemExit('Запустите на новом сервере mtdcxvxamn от root.')
    os.umask(0o077)
    app = Path('/opt/nuvora')
    template = app/'templates/lanka/map.html'
    old = template.read_text()
    pattern = r'{%\s*block\s+head\s*%}.*?{%\s*endblock\s*%}'
    if len(re.findall(pattern, old, re.S)) != 1:
        raise SystemExit('Неожиданный шаблон карты. Ничего не изменено.')
    source = Path(sys.argv[1]).read_bytes()
    if b'new ol.Map' not in source:
        raise SystemExit('Не найден новый код карты.')
    print('Скачиваем официальную библиотеку OpenLayers…', flush=True)
    with urllib.request.urlopen(URL, timeout=90) as response:
        raw = response.read(64*1024*1024+1)
    if len(raw) > 64*1024*1024:
        raise SystemExit('Пакет превышает предел. Сайт не изменён.')
    files = bundle(raw)
    head = '''{% block head %}<link rel="stylesheet" href="/static/lanka/openlayers-10.11.0.css?v={{ static_v }}"><script defer src="/static/lanka/openlayers-10.11.0.js?v={{ static_v }}"></script><script defer src="/static/lanka/map-openlayers.js?v={{ static_v }}"></script>{% endblock %}'''
    updated = re.sub(pattern, lambda _: head, old, count=1, flags=re.S)
    changes = {app/'static/lanka'/name:value for name,value in files.items()}
    changes[app/'static/lanka/map-openlayers.js'] = source
    changes[template] = updated.encode()
    backup = Path('/root')/('lanka-before-openlayers-'+datetime.now().strftime('%Y%m%d-%H%M%S-%f'))
    backup.mkdir(mode=0o700)
    account = pwd.getpwnam('nuvora')
    saved = {}
    for path in changes:
        if path.exists():
            saved[path] = path.read_bytes()
            dest=backup/path.relative_to(app);dest.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(path,dest)
        else:
            saved[path] = None
    try:
        for path, content in changes.items():
            path.write_bytes(content)
            path.chmod(0o644)
            os.chown(path,account.pw_uid,account.pw_gid)
        subprocess.run(['systemctl','restart','nuvora'], check=True)
        deadline=time.monotonic()+60
        while time.monotonic()<deadline:
            try:
                connection=http.client.HTTPConnection('127.0.0.1',8000,timeout=3)
                connection.request('GET','/healthz',headers={'Host':'nvra.pro'})
                ok=connection.getresponse().status==200;connection.close()
                if ok:break
            except OSError:pass
            time.sleep(1)
        else:raise RuntimeError('Служба не запустилась.')
    except BaseException:
        for path,content in saved.items():
            if content is None:path.unlink(missing_ok=True)
            else:path.write_bytes(content);path.chmod(0o644);os.chown(path,account.pw_uid,account.pw_gid)
        subprocess.run(['systemctl','restart','nuvora'],check=False)
        raise
    print('Карта переведена на OpenLayers. Leaflet больше не подключается. Подпись OpenStreetMap сохранена.',flush=True)
    print('Резервная копия:',backup)
    print('Откройте: https://nvra.pro/lanka/map?engine=openlayers')


if __name__ == '__main__':
    main()
