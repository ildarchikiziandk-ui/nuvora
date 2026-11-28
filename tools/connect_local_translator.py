"""Подключает готовую отдельную службу. Не перезаписывает конфигурацию сайта."""
import grp
import json
import os
from pathlib import Path
import tempfile
import urllib.request


def main():
    if os.geteuid() != 0:
        raise SystemExit('Запустите от root.')
    target = Path('/etc/nuvora-translator.json')
    if target.exists():
        raise SystemExit('Настройки уже существуют. Остановлено без перезаписи.')
    token = Path('/opt/nuvora-translator/token').read_text().strip()
    if len(token) < 32:
        raise SystemExit('Нет токена службы.')
    request = urllib.request.Request('http://127.0.0.1:8092/translate',
        data=json.dumps({'texts': ['Привет, мир!'], 'sourceLanguageCode': 'ru', 'targetLanguageCode': 'kk'}).encode(),
        headers={'Authorization': 'Bearer ' + token, 'Content-Type': 'application/json'})
    with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(request, timeout=180) as response:
        data = json.load(response)
    if not data.get('translations', [{}])[0].get('text'):
        raise SystemExit('Проверка перевода не прошла.')
    fd, filename = tempfile.mkstemp(prefix='nuvora-translator-', dir='/etc')
    try:
        with os.fdopen(fd, 'w') as file:
            json.dump({'provider': 'local', 'local_token': token, 'global_daily': 30000, 'user_daily': 3000}, file)
        os.chown(filename, 0, grp.getgrnam('nuvora').gr_gid)
        os.chmod(filename, 0o640)
        os.link(filename, target)
    finally:
        os.unlink(filename)
    print('Локальный перевод проверен и подключён. Ключ не выведен. Внешнего провайдера нет.')


if __name__ == '__main__':
    main()
