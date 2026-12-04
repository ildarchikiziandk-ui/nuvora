"""Restore the previous layout, then add a shared per-account accent safely."""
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
ASSETS = ('packs/appearance/__init__.py', 'static/packs/appearance/accent.css',
          'static/packs/appearance/accent.js', 'templates/packs/appearance/head.html',
          'templates/packs/appearance/settings.html')
TEMPLATES = ('templates/base.html', 'templates/lanka/base.html',
             'templates/discover/layout.html', 'school/templates/base.html', 'templates/home.html', 'templates/settings.html')
HEAD = b'{% include "packs/appearance/head.html" %}'
EDITORIAL = re.compile(rb'<link\s+rel="stylesheet"\s+href="/static/(?:css/|lanka/|discover/)?editorial\.css\?v=20261204-1">\s*')


def git(*args):
    return subprocess.check_output(['git', '-c', f'safe.directory={APP}', '-C', str(APP), *args])


def patch_template(name, current, previous_home=None, original_home=None):
    updated = EDITORIAL.sub(b'', current)
    if name == 'templates/home.html':
        return original_home if current == previous_home else current
    if name in ('templates/base.html', 'templates/discover/layout.html') and HEAD not in updated:
        if updated.count(b'</head>') != 1:
            raise RuntimeError(f'Неожиданная разметка {name}. Сайт не изменён.')
        extra = HEAD + b'\n'
        if name == 'templates/discover/layout.html':
            extra = (b'<link rel="stylesheet" href="/static/packs/appearance/accent.css?v={{ static_v }}">' + extra +
                     b'<script defer src="/static/packs/appearance/accent.js?v={{ static_v }}"></script>\n')
        updated = updated.replace(b'</head>', extra + b'</head>', 1)
    return updated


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
                for path in ('/healthz', '/', '/login', '/static/packs/appearance/accent.css', '/appearance/brand/mark/2563eb.svg'):
                    connection.request('GET', path, headers={'Host': 'nvra.pro'})
                    response = connection.getresponse()
                    body = response.read()
                    if response.status != 200 or not body:
                        raise OSError(f'{path}: HTTP {response.status}')
                    if path == '/' and b'/static/css/editorial.css' in body:
                        raise OSError('Не отключён прежний экспериментальный стиль.')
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
    old_settings = git('show', '6426e3e3e84b6a6fb56fb3c4c195eccbbd17889c:templates/settings.html')
    new_settings = git('show', f'{revision}:templates/settings.html')
    swatch = re.compile(rb'<label title="{{ c }}"[^\n]*?</label>')
    old_swatch = swatch.search(old_settings).group()
    new_swatch = re.search(rb'<label class="nv-colour-option"[^\n]*?</label>', new_settings).group()
    previous_home = git('show', '6426e3e3e84b6a6fb56fb3c4c195eccbbd17889c:templates/home.html')
    original_home = git('show', '6330f2b10193a994feef276b0e14805611dae128:templates/home.html')
    for relative in (*ASSETS, *TEMPLATES):
        path = APP / relative
        if path.resolve() != path:
            raise RuntimeError(f'Неожиданный путь {relative}. Сайт не изменён.')
        original = path.read_bytes() if path.exists() else None
        if relative in TEMPLATES:
            if original is None:
                raise RuntimeError(f'Нет шаблона {relative}. Сайт не изменён.')
            new = patch_template(relative, original, previous_home, original_home)
            if relative == 'templates/settings.html' and original.count(old_swatch) == 1:
                new = new.replace(old_swatch, new_swatch, 1)
        else:
            new = git('show', f'{revision}:{relative}')
            if original is not None and original != new:
                raise RuntimeError(f'{relative} уже изменён на сервере. Сайт не изменён.')
        if new == original:
            continue
        if path.suffix == '.py':
            compile(new, str(path), 'exec')
        parent = path.parent
        while not parent.exists():
            parent = parent.parent
        metadata = path.stat() if original is not None else parent.stat()
        pending.append((path, original, new, stat.S_IMODE(metadata.st_mode) if original is not None else 0o644,
                        (metadata.st_uid, metadata.st_gid)))
    if not pending:
        print('Прежний дизайн и новые акценты уже установлены.')
        return
    folder = Path(tempfile.mkdtemp(prefix='nuvora-accent-backup-', dir='/root'))
    for path, original, _, _, _ in pending:
        if original is not None:
            target = folder / path.relative_to(APP)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(original)
    print(f'Резервная копия: {folder}', flush=True)
    applied = []
    created = []
    try:
        for path, original, new, mode, owner in pending:
            missing = []
            parent = path.parent
            while not parent.exists():
                missing.append(parent)
                parent = parent.parent
            for directory in reversed(missing):
                directory.mkdir(mode=0o755)
                os.chmod(directory, 0o755)
                os.chown(directory, *owner)
                created.append(directory)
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
        for directory in reversed(created):
            # Python may already have populated __pycache__; leave nonempty dirs.
            try:
                directory.rmdir()
            except OSError:
                pass
        subprocess.run(['systemctl', 'restart', 'nuvora', 'nuvora-school'], check=True)
        print(f'Прежние файлы восстановлены. Резервная копия: {folder}', flush=True)
        raise
    print('Готово: прежний дизайн восстановлен, акцент применяется ко всему интерфейсу Nuvora. Выберите цвет в Настройки → Внешний вид.')


if __name__ == '__main__':
    main()
