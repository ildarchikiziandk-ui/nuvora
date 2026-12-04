"""Install the interface without resetting Git, databases or server configuration."""
import http.client
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import tempfile
import time

APP = Path('/opt/nuvora')
BASE = '6330f2b10193a994feef276b0e14805611dae128'
ASSETS = ('static/css/editorial.css', 'static/lanka/editorial.css',
          'static/discover/editorial.css', 'school/static/editorial.css')
MERGED = ('templates/home.html', 'templates/login.html', 'static/js/app.js')
LINKS = {'templates/base.html': '/static/css/editorial.css',
         'templates/lanka/base.html': '/static/lanka/editorial.css',
         'templates/discover/layout.html': '/static/discover/editorial.css',
         'school/templates/base.html': '/static/editorial.css'}


def git(*args):
    return subprocess.check_output(['git', '-c', f'safe.directory={APP}', '-C', str(APP), *args])


def merge(current, base, release, label):
    if current == release or current == base:
        return release
    with tempfile.TemporaryDirectory(prefix='nuvora-interface-merge-') as folder:
        paths = []
        for name, body in [('server', current), ('base', base), ('release', release)]:
            path = Path(folder) / name
            path.write_bytes(body)
            paths.append(str(path))
        result = subprocess.run(['git', 'merge-file', '-p', *paths], capture_output=True)
    if result.returncode:
        raise RuntimeError(f'Правки пересекаются в {label}. Файлы сайта не изменены.')
    return result.stdout


def insert_link(current, url):
    if url.encode() in current:
        return current
    if current.count(b'</head>') != 1:
        raise RuntimeError('Не найдена единственная секция head. Файлы сайта не изменены.')
    link = f'<link rel="stylesheet" href="{url}?v=20261204-1">\n'.encode()
    return current.replace(b'</head>', link + b'</head>', 1)


def write(path, body, mode, owner):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as handle:
        temporary = Path(handle.name)
        try:
            handle.write(body)
            handle.flush()
            os.fchmod(handle.fileno(), mode)
            os.fchown(handle.fileno(), *owner)
            os.replace(temporary, path)
        finally:
            temporary.unlink(missing_ok=True)


def healthy():
    deadline = time.monotonic() + 40
    while time.monotonic() < deadline:
        try:
            connection = http.client.HTTPConnection('127.0.0.1', 8000, timeout=3)
            try:
                for path in ('/healthz', '/', '/login', '/static/css/editorial.css'):
                    connection.request('GET', path, headers={'Host': 'nvra.pro'})
                    response = connection.getresponse()
                    body = response.read()
                    if response.status != 200 or not body:
                        raise OSError(f'{path}: HTTP {response.status}')
                school = http.client.HTTPConnection('127.0.0.1', 8010, timeout=3)
                try:
                    school.request('GET', '/', headers={'Host': 'school.nvurl.ru'})
                    response = school.getresponse()
                    response.read()
                    if response.status not in (200, 302, 303, 307):
                        raise OSError(f'school: HTTP {response.status}')
                finally:
                    school.close()
                return
            finally:
                connection.close()
        except (OSError, http.client.HTTPException):
            time.sleep(1)
    raise RuntimeError('Не прошла проверка запуска сайта.')


def main():
    if os.geteuid() != 0 or len(sys.argv) != 2 or not re.fullmatch('[a-f0-9]{40}', sys.argv[1]):
        raise SystemExit('Запустите от root с полным хешем выпуска.')
    if os.uname().nodename.split('.')[0] != 'mtdcxvxamn':
        raise SystemExit('Стоп: нужен новый сервер mtdcxvxamn.')
    os.umask(0o077)
    revision = sys.argv[1]
    git('fetch', '--no-tags', 'https://github.com/ildarchikiziandk-ui/nuvora.git', revision)
    pending = []
    for relative in (*ASSETS, *MERGED, *LINKS):
        path = APP / relative
        if path.resolve() != path or not path.parent.is_dir():
            raise RuntimeError(f'Неожиданный путь {relative}. Сайт не изменён.')
        original = path.read_bytes() if path.exists() else None
        if relative in LINKS:
            if original is None:
                raise RuntimeError(f'Нет шаблона {relative}. Сайт не изменён.')
            new = insert_link(original, LINKS[relative])
        else:
            new = git('show', f'{revision}:{relative}')
            if relative in MERGED:
                if original is None:
                    raise RuntimeError(f'Нет файла {relative}. Сайт не изменён.')
                new = merge(original, git('show', f'{BASE}:{relative}'), new, relative)
            elif original is not None and original != new:
                raise RuntimeError(f'{relative} уже изменён на сервере. Сайт не изменён.')
        if new == original:
            continue
        metadata = path.stat() if original is not None else path.parent.stat()
        pending.append((path, original, new, stat.S_IMODE(metadata.st_mode) if original is not None else 0o644,
                        (metadata.st_uid, metadata.st_gid)))
    if not pending:
        print('Обновление уже установлено.')
        return
    folder = Path(tempfile.mkdtemp(prefix='nuvora-interface-backup-', dir='/root'))
    for path, original, _, _, _ in pending:
        if original is not None:
            target = folder / path.relative_to(APP)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(original)
    print(f'Резервная копия: {folder}', flush=True)
    applied = []
    try:
        for path, original, new, mode, owner in pending:
            write(path, new, mode, owner)
            applied.append((path, original, mode, owner))
        subprocess.run(['systemctl', 'restart', 'nuvora', 'nuvora-school'], check=True)
        healthy()
    except BaseException:
        for path, original, mode, owner in reversed(applied):
            if original is None:
                path.unlink(missing_ok=True)
            else:
                write(path, original, mode, owner)
        subprocess.run(['systemctl', 'restart', 'nuvora', 'nuvora-school'], check=True)
        print(f'Прежние файлы восстановлены. Резервная копия: {folder}', flush=True)
        raise
    print('Интерфейс обновлён. Главная, вход, стили и /healthz: OK. Базы и настройки не изменялись.')


if __name__ == '__main__':
    main()
