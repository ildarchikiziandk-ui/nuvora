"""Выпуск 76f74cb на mtdcxvxamn: сохраняет локальный код, данные и рабочее окружение."""
import argparse
import ast
import fcntl
import http.client
import json
import os
from pathlib import Path
import pwd
import shutil
import socket
import signal
import sqlite3
import subprocess
import sys
import tempfile
import time

if __package__:
    from .server_update_merge import FILES, resolve
else:
    from server_update_merge import FILES, resolve

BASE = '3cecab05558f2083a1edfc19f6bede9977593869'
PREVIOUS = 'fa8d504a7eca21c7ac59a57c32ab3f9147e189ef'
TARGET = '76f74cbb79e7acd63e690d64d05a4c36eb64efed'
LOG = None


class Stop(Exception):
    pass


def run(args, cwd=None, env=None, check=True):
    # Git пишет метаданные читаемыми для службы; секретные бэкапы остаются в root 0700.
    child_umask = 0o022 if str(args[0]) == 'git' else -1
    with subprocess.Popen([str(x) for x in args], cwd=cwd, env=env, umask=child_umask, stdout=subprocess.PIPE, stderr=subprocess.PIPE) as process:
        start = time.monotonic()
        try:
            while True:
                try:
                    out, err = process.communicate(timeout=20)
                    break
                except subprocess.TimeoutExpired:
                    print(f'Проверка продолжается: {int(time.monotonic()-start)} сек.', flush=True)
        except BaseException:
            process.kill()
            process.wait()
            raise
        result = subprocess.CompletedProcess(args, process.returncode, out, err)
    sensitive = str(args[0]) == 'systemctl' and ('Environment' in args or 'cat' in args)
    if LOG:
        with LOG.open('ab') as log:
            log.write(b'[protected service settings omitted]\n' if sensitive else result.stdout + result.stderr)
    if check and result.returncode:
        raise Stop(f'Проверка остановилась (код {result.returncode}). Подробности: {LOG}')
    return result


def git(repo, *args, check=True, env=None):
    result = run(['git', '-c', f'safe.directory={repo}', '-c', 'core.hooksPath=/dev/null',
                  '-c', 'commit.gpgsign=false', '-C', repo, *args], env=env, check=check)
    return result.stdout.decode().strip() if check else result


def checked_path(value):
    p = Path(value)
    if not value or not p.parts or p.is_absolute() or '..' in p.parts or '.git' in p.parts:
        raise Stop('Неожиданный путь в обновлении.')
    if p.parts[0] in {'venv', '.venv', 'uploads', 'data', '.cache'} or (p.name.startswith('.env') and p.name != '.env.example') or p.name in {'.secret_key', '.vapid.json'} or p.name.endswith(('.db', '.db-wal', '.db-shm', '.sqlite', '.sqlite-wal', '.sqlite-shm', '.sqlite3', '.sqlite3-wal', '.sqlite3-shm')):
        raise Stop('Обновление затрагивает данные или секреты; автоматически не применено.')
    return p


def tree_paths(repo, commit):
    return set(filter(None, git(repo, 'ls-tree', '-r', '-z', '--name-only', commit).split('\0')))


def live_matches(app, stage, snapshot, index):
    # Отдельный индекс: проверка не меняет ни индекс, ни файлы рабочего сайта.
    env = dict(os.environ, GIT_INDEX_FILE=str(index))
    args = ['git', '-c', f'safe.directory={stage}', '--git-dir', stage / '.git', '--work-tree', app]
    run([*args, 'read-tree', snapshot], env=env)
    result = run([*args, 'diff', '--no-ext-diff', '--quiet', snapshot, '--'], env=env, check=False)
    if result.returncode:
        raise Stop('Код сайта отличается от сохранённой копии. Рабочие файлы не перезаписаны.')
    known = tree_paths(stage, snapshot)
    for value in filter(None, git(app, 'ls-files', '--others', '--exclude-standard', '-z').split('\0')):
        if Path(value).parts[0] in {'routers', 'services', 'templates', 'static', 'school', 'tests', 'packs'} and Path(value).suffix in {'.py', '.html', '.js', '.css', '.json'} and value not in known:
            raise Stop(f'После подготовки появился новый серверный файл: {value}. Он сохранён, выпуск остановлен.')


def resolve_previous(stage, backup):
    names = set(filter(None, git(stage, 'diff', '--name-only', '--diff-filter=U').splitlines()))
    if not names:
        return
    if names != set(FILES) or git(stage, 'rev-parse', 'MERGE_HEAD') != PREVIOUS:
        raise Stop('Обнаружены другие конфликты. Рабочий сайт не изменён: ' + ', '.join(sorted(names)))
    output = {name: resolve(name, (stage / name).read_text()) for name in sorted(names)}
    for name, value in output.items():
        saved = backup / name
        saved.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(stage / name, saved)
        (stage / name).write_text(value)
    git(stage, 'add', '--', *sorted(names))


def commit_merge(stage, message):
    if (stage / '.git/MERGE_HEAD').exists():
        git(stage, 'commit', '-m', message)


def sqlite_backup(source, destination):
    deadline = time.monotonic() + 120
    def progress(*args):
        if time.monotonic() > deadline:
            raise Stop('Истекло время резервного копирования базы.')
    source_db = sqlite3.connect(source.resolve().as_uri() + '?mode=ro', uri=True, timeout=30)
    dest_db = sqlite3.connect(destination)
    try:
        source_db.backup(dest_db, pages=512, progress=progress, sleep=0.1)
        if dest_db.execute('PRAGMA integrity_check').fetchall() != [('ok',)]:
            raise Stop('Резервная база не прошла проверку. Выпуск отменён.')
    finally:
        dest_db.close()
        source_db.close()


def response(port, path):
    connection = http.client.HTTPConnection('127.0.0.1', port, timeout=4)
    try:
        connection.request('GET', path, headers={'Host': 'nvra.pro', 'Connection': 'close'})
        result = connection.getresponse()
        return result.status, dict((k.lower(), v) for k, v in result.getheaders())
    finally:
        connection.close()


def health(include_lanka=True, school=False, seconds=90):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        try:
            if response(8000, '/healthz')[0] != 200:
                raise AssertionError('healthz')
            if response(8000, '/')[0] != 200:
                raise AssertionError('homepage')
            if include_lanka:
                status, headers = response(8000, '/lanka')
                if status != 200 or 'no-store' not in headers.get('cache-control', '') or 'noindex' not in headers.get('x-robots-tag', ''):
                    raise AssertionError('private portal')
            if school:
                if response(8010, '/')[0] not in (200, 302, 303, 307):
                    raise AssertionError('school')
            return True
        except (OSError, http.client.HTTPException, AssertionError):
            time.sleep(1)
    return False


def safe_destination(app, relative):
    p = checked_path(relative)
    destination = app / p
    for parent in destination.parents:
        if parent == app:
            break
        if parent.is_symlink():
            raise Stop('Каталог кода является ссылкой; автоматическое обновление остановлено.')
    return destination


def atomic_copy(source, destination, mode, uid, gid):
    destination.parent.mkdir(parents=True, exist_ok=True, mode=0o755)
    fd, temporary = tempfile.mkstemp(prefix='.nuvora-release-', dir=destination.parent)
    try:
        with os.fdopen(fd, 'wb') as output, source.open('rb') as original:
            shutil.copyfileobj(original, output)
        os.chmod(temporary, mode)
        os.chown(temporary, uid, gid)
        os.replace(temporary, destination)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def app_configuration(app, interpreter):
    # Только config: не импортируем main и не запускаем миграции на рабочей базе.
    code = '''import json, os, config
from sqlalchemy.engine import make_url
from pathlib import Path
u = make_url(config.DATABASE_URL)
if u.get_backend_name() != 'sqlite' or not u.database or u.database == ':memory:':
    raise RuntimeError('Для этой базы нужен отдельный способ резервного копирования')
if not config.COOKIE_SECURE:
    raise RuntimeError('Для портала требуется COOKIE_SECURE=1')
if len(config.SECRET_KEY) < 20:
    raise RuntimeError('Не настроен действующий ключ сайта')
print(json.dumps({'database':str((Path(config.BASE_DIR)/u.database).resolve()), 'uploads':str(Path(config.UPLOAD_DIR).resolve())}))'''
    service = run(['systemctl', 'show', 'nuvora', '-p', 'Environment', '--value']).stdout.decode()
    import shlex
    extra = dict(item.split('=', 1) for item in shlex.split(service) if '=' in item)
    env = dict(os.environ)
    env.update(extra)
    env['VAPID_AUTO'] = '0'
    result = run([interpreter, '-c', code], cwd=app, env=env)
    return json.loads(result.stdout)


def deploy(app, stage, snapshot, merged, folder, config):
    changes = list(filter(None, git(stage, 'diff', '--name-only', '-z', '--no-renames', snapshot, merged).split('\0')))
    tracked_new = tree_paths(stage, merged)
    tracked_old = tree_paths(stage, snapshot)
    user = pwd.getpwnam('nuvora')
    saved = {}
    for name in changes:
        dest = safe_destination(app, name)
        if dest.exists() and name not in tracked_old:
            raise Stop(f'Новый файл пересекается с серверным: {name}')
        if dest.is_symlink() or (dest.exists() and not dest.is_file()):
            raise Stop(f'Необычный тип файла: {name}')
        if name in tracked_new and ((stage / name).is_symlink() or not (stage / name).is_file()):
            raise Stop(f'Новый файл отсутствует: {name}')
        if dest.exists():
            stat = dest.stat()
            copy = folder / 'restore-code' / name
            copy.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(dest, copy)
            saved[name] = (copy, stat.st_mode & 0o777, stat.st_uid, stat.st_gid)
        else:
            saved[name] = None
    school = run(['systemctl', 'is-active', '--quiet', 'nuvora-school'], check=False).returncode == 0
    services = ['nuvora'] + (['nuvora-school'] if school else [])
    old_index = folder / 'original.index'
    index_stat = (app / '.git/index').stat()
    shutil.copy2(app / '.git/index', old_index)
    before = git(app, 'rev-parse', 'HEAD')
    head_changed = False
    copying = False
    stopped = False
    try:
        stopped = True
        run(['systemctl', 'stop', *services])
        live_matches(app, stage, snapshot, folder / 'check-stopped.index')
        print('Службы остановлены на время резервной копии и переключения.', flush=True)
        backup = folder / 'data-backup'
        backup.mkdir(mode=0o700)
        for name in ('.env', '.secret_key', '.vapid.json', 'school/.env'):
            source = app / name
            if source.is_file():
                dest = backup / name
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(source, dest)
        (backup / 'nuvora.service.txt').write_bytes(run(['systemctl', 'cat', 'nuvora']).stdout)
        for number, source in enumerate(dict.fromkeys([Path(config['database']), app/'places.sqlite', app/'school/data/school.db'])):
            if source.is_file():
                sqlite_backup(source, backup / f'database-{number}.sqlite')
        uploads = Path(config['uploads'])
        if uploads.is_dir():
            run(['tar', '-cf', backup / 'uploads.tar', '-C', uploads, '.'])
        copying = True
        for name in changes:
            destination = safe_destination(app, name)
            if name in tracked_new:
                mode = 0o755 if (stage / name).stat().st_mode & 0o111 else 0o644
                atomic_copy(stage / name, destination, mode, user.pw_uid, user.pw_gid)
            elif destination.exists():
                destination.unlink()
        run(['systemctl', 'start', *services])
        if not health(school=school):
            raise Stop('Новая версия не прошла проверку главной страницы или /lanka.')
        git(app, 'fetch', '--no-tags', '--no-write-fetch-head', str(stage), merged)
        git(app, 'update-ref', 'refs/heads/ildarrr', merged, before)
        head_changed = True
        git(app, 'read-tree', merged)
        print('Обновление установлено. Главная, /healthz и закрытый /lanka отвечают корректно.', flush=True)
    except BaseException:
        if copying:
            run(['systemctl', 'stop', *services], check=False)
            for name, original in saved.items():
                destination = safe_destination(app, name)
                if original:
                    atomic_copy(original[0], destination, original[1], original[2], original[3])
                elif destination.is_file():
                    destination.unlink()
            if head_changed:
                git(app, 'update-ref', 'refs/heads/ildarrr', before, merged)
            atomic_copy(old_index, app / '.git/index', index_stat.st_mode & 0o777, index_stat.st_uid, index_stat.st_gid)
            print('Прежний код восстановлен. Данные не откатывались; добавленные таблицы сохранены.', flush=True)
        if stopped:
            run(['systemctl', 'start', *services], check=False)
            print('Проверка прежней версии:', 'OK' if health(False, school, 45) else 'нужна диагностика службы', flush=True)
        raise



def runtime_smoke(app, stage, folder, config, interpreter=None):
    """Проверяет настоящий сервер на SQLite-копии, без фоновых задач и внешних ключей."""
    copy = folder / 'runtime.sqlite'
    sqlite_backup(Path(config['database']), copy)
    import shlex
    values = {}
    for line in (app / '.env').read_text().splitlines():
        line = line.strip()
        if line and not line.startswith('#') and '=' in line:
            key, value = line.split('=', 1)
            values[key.strip()] = value.strip().strip('"').strip("'")
    values.update(os.environ)
    settings = run(['systemctl', 'show', 'nuvora', '-p', 'Environment', '--value']).stdout.decode()
    values.update(dict(item.split('=', 1) for item in shlex.split(settings) if '=' in item))
    secret = values.get('SECRET_KEY') or ((app/'.secret_key').read_text().strip() if (app/'.secret_key').exists() else '')
    if len(secret) < 20:
        raise Stop('Не найден действующий ключ для проверки копии базы.')
    env = {key: value for key, value in os.environ.items() if key in {'PATH', 'HOME', 'LANG', 'LC_ALL', 'TMPDIR'}}
    env.update(DATABASE_URL='sqlite:///'+str(copy), SECRET_KEY=secret,
               SITE_URL='https://nvra.pro', COOKIE_SECURE='1', VAPID_AUTO='0',
               SMTP_USER='', SMTP_PASSWORD='', SEMANTIC_REVIEW_ENABLED='0',
               UPLOAD_DIR=str(folder/'empty-uploads'), APP_CACHE_DIR=str(folder/'runtime-cache'))
    for key in ('MESSAGE_KEY', 'LANKA_FILE_KEY'):
        if values.get(key):
            env[key] = values[key]
    log_path = folder/'runtime.log'
    process = None
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener, log_path.open('wb') as log:
            listener.bind(('127.0.0.1', 0))
            listener.listen(128)
            port = listener.getsockname()[1]
            process = subprocess.Popen([str(interpreter or app/'venv/bin/python'), '-m', 'uvicorn',
                'main:app', '--fd', str(listener.fileno()), '--lifespan', 'off', '--no-access-log'],
                cwd=stage, env=env, pass_fds=(listener.fileno(),), stdout=log, stderr=log)
            deadline = time.monotonic() + 90
            while time.monotonic() < deadline and process.poll() is None:
                try:
                    statuses = [response(port, path)[0] for path in ('/healthz', '/')]
                    status, headers = response(port, '/lanka')
                    if statuses == [200, 200] and status == 200 and 'no-store' in headers.get('cache-control', '') and 'noindex' in headers.get('x-robots-tag', ''):
                        print('Запуск на копии базы: главная, /healthz и /lanka — OK.', flush=True)
                        return
                except (OSError, http.client.HTTPException):
                    pass
                time.sleep(1)
        raise Stop(f'Подготовленная версия не запустилась на копии базы. Рабочий сайт не изменён. Журнал: {log_path}')
    finally:
        if process and process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()


def main():
    global LOG
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--stage', type=Path, default=Path('/root/nuvora-update-qisraa4s/candidate'))
    parser.add_argument('--runtime-check', action='store_true', help='Разовый выпуск с проверкой запуска на копии рабочей базы вместо pytest')
    args = parser.parse_args()
    if os.geteuid() != 0 or socket.gethostname().split('.')[0] != 'mtdcxvxamn':
        raise Stop('Запустите от root на новом сервере mtdcxvxamn.')
    os.umask(0o077)
    lock = open('/root/nuvora-safe-update.lock', 'w')
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    app, stage = Path('/opt/nuvora'), args.stage.resolve()
    folder = Path(tempfile.mkdtemp(prefix='nuvora-release-', dir='/root'))
    LOG = folder / 'checks.log'
    print('Журнал и резервная копия:', folder, flush=True)
    def interrupted(signum, frame):
        raise Stop('Выпуск прерван сигналом; проверяем возврат прежнего кода.')
    signal.signal(signal.SIGTERM, interrupted)
    signal.signal(signal.SIGHUP, interrupted)
    if (stage / '.env').exists() or (stage / '.env').is_symlink():
        raise Stop('В тестовой копии обнаружен .env. Тесты не запускались.')
    if not (stage / '.git').is_dir() or git(app, 'rev-parse', 'HEAD') != BASE or git(app, 'branch', '--show-current') != 'ildarrr':
        raise Stop('Состояние репозитория отличается от проверенного. Выпуск не применён.')
    checkpoint = stage.parent / 'original-live-commit'
    snapshot = checkpoint.read_text().strip() if checkpoint.exists() else git(stage, 'rev-parse', 'HEAD')
    if not checkpoint.exists():
        checkpoint.write_text(snapshot + '\n')
    # Ожидается ещё не установленная серверная копия, основанная на 3cecab0.
    if not git(stage, 'merge-base', snapshot, BASE) == BASE:
        raise Stop('Неизвестная история подготовленной копии.')
    live_matches(app, stage, snapshot, folder / 'check-live.index')
    cfg = app_configuration(app, app/'venv/bin/python')
    resolve_previous(stage, folder / 'unresolved-backup')
    commit_merge(stage, 'Объединены серверные правки и предыдущие обновления')
    git(stage, 'bundle', 'create', str(folder/'before-lanka.bundle'), 'HEAD')
    merge = git(stage, 'merge', '--no-commit', '--no-ff', TARGET, check=False)
    conflicts = git(stage, 'diff', '--name-only', '--diff-filter=U')
    if merge.returncode or conflicts:
        print('Новые конфликты:', conflicts or 'см. журнал', flush=True)
        raise Stop('Подготовка остановлена до изменения работающего сайта.')
    commit_merge(stage, 'Добавлен выпуск Sri Lanka 2027 с сохранением серверного кода')
    if git(stage, 'status', '--porcelain', '--untracked-files=no'):
        raise Stop('В подготовленной копии есть незакоммиченные правки. Сначала нужна их проверка.')
    merged = git(stage, 'rev-parse', 'HEAD')
    if (app/'requirements.txt').read_bytes() != (stage/'requirements.txt').read_bytes():
        raise Stop('Требования к библиотекам изменились. Рабочее окружение не заменено.')
    for name in tree_paths(stage, merged):
        if name.endswith('.py'):
            ast.parse((stage / name).read_text(), filename=name)
    if args.runtime_check:
        print('Проверяем запуск подготовленного сайта на копии базы…', flush=True)
        runtime_smoke(app, stage, folder, cfg)
    else:
        print('Код объединён. Проверяем его в отдельном окружении и тестовой базе…', flush=True)
        test_env = folder / 'test-venv'
        run([sys.executable, '-m', 'venv', test_env])
        run([test_env/'bin/python', '-m', 'pip', 'install', '-q', '-r', stage/'requirements.txt', 'pytest'])
        env = {key: value for key, value in os.environ.items() if key in {'PATH', 'HOME', 'LANG', 'LC_ALL', 'TMPDIR', 'SSL_CERT_FILE', 'SSL_CERT_DIR'}}
        env.update(VAPID_AUTO='0', SMTP_USER='', SMTP_PASSWORD='', YANDEX_TRANSLATE_API_KEY='', YANDEX_TRANSLATE_FOLDER_ID='', NUVORA_TRANSLATOR_CONFIG=str(folder/'no-live-translator.json'))
        tests = run([test_env/'bin/python', '-m', 'pytest', '-q', '-x', '--tb=short'], cwd=stage, env=env, check=False)
        (folder / 'tests.log').write_bytes(tests.stdout + tests.stderr)
        if tests.returncode:
            print('\n'.join((tests.stdout + tests.stderr).decode(errors='replace').splitlines()[-40:]), flush=True)
            raise Stop('Тесты объединённой версии не прошли. Работающий сайт не изменён.')
    live_matches(app, stage, snapshot, folder / 'check-ready.index')
    git(stage, 'bundle', 'create', str(folder/'release.bundle'), 'HEAD')
    print('Проверки пройдены. Создаём резервную копию данных и переключаем код…', flush=True)
    deploy(app, stage, snapshot, merged, folder, cfg)
    print('Откройте https://nvra.pro/admin/lanka для создания первого администратора путеводителя.', flush=True)
    print('Резервная копия:', folder, flush=True)


if __name__ == '__main__':
    try:
        main()
    except (Stop, ValueError, OSError, subprocess.SubprocessError) as error:
        print('ОСТАНОВЛЕНО:', str(error), file=sys.stderr)
        if LOG:
            print('Подробности:', LOG, file=sys.stderr)
        raise SystemExit(1)
