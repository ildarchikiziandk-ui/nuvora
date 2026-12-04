"""Apply the first Nuvora 4 package over local server code, with a cloned-DB smoke test."""
import http.client
import json
import os
from pathlib import Path
import re
import shutil
import socket
import sqlite3
import stat
import subprocess
import sys
import tempfile
import time

APP = Path('/opt/nuvora')
BASE = '27c40922513fb20528d711716ed5f51ca8007a2f'
FILES = ('database.py', 'migrations.py', 'routers/feed.py', 'routers/messages.py', 'routers/notifications.py',
         'services/feed.py', 'services/recommend.py', 'static/js/app.js', 'templates/notifications.html',
         'packs/v4/__init__.py', 'static/packs/v4/tools.js')


def git(*args):
    return subprocess.check_output(['git', '-c', f'safe.directory={APP}', '-C', str(APP), *args])


def merge(current, base, target, name):
    if current == target or current == base:
        return target
    with tempfile.TemporaryDirectory(prefix='nuvora-v4-merge-') as folder:
        paths=[]
        for label, body in [('server',current),('base',base),('release',target)]:
            path=Path(folder)/label;path.write_bytes(body);paths.append(str(path))
        result=subprocess.run(['git','merge-file','-p',*paths],capture_output=True)
    if result.returncode:
        raise RuntimeError(f'Есть пересекающиеся серверные правки: {name}. Рабочие файлы не изменены.')
    return result.stdout


def write(path, data, mode, owner):
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as handle:
        temporary=Path(handle.name)
        try:
            handle.write(data);handle.flush()
            os.fchmod(handle.fileno(),mode);os.fchown(handle.fileno(),*owner)
            os.replace(temporary,path)
        finally:temporary.unlink(missing_ok=True)


def mkdir(path, owner):
    missing=[]
    while not path.exists():missing.append(path);path=path.parent
    for directory in reversed(missing):
        directory.mkdir(mode=0o755);os.chmod(directory,0o755);os.chown(directory,*owner)


def db_copy(source,target):
    with sqlite3.connect(f'file:{source}?mode=ro',uri=True) as src, sqlite3.connect(target) as dst:
        src.backup(dst)
        if dst.execute('PRAGMA quick_check').fetchall()!=[('ok',)]:
            raise RuntimeError('Не прошла проверка резервной копии базы.')


def check(port, paths, deadline=40):
    until=time.monotonic()+deadline
    while time.monotonic()<until:
        connection=http.client.HTTPConnection('127.0.0.1',port,timeout=3)
        try:
            for path, statuses in paths:
                connection.request('GET',path,headers={'Host':'nvra.pro'})
                response=connection.getresponse();response.read()
                if response.status not in statuses:raise OSError(f'{path}: HTTP {response.status}')
            return
        except (OSError,http.client.HTTPException):time.sleep(1)
        finally:connection.close()
    raise RuntimeError('Не прошла проверка запуска сайта.')


def smoke(folder,pending):
    candidate=folder/'candidate'
    shutil.copytree(APP,candidate,ignore=shutil.ignore_patterns('.git','venv','.venv','.cache','__pycache__','uploads','data','*.db','*.db-*','*.sqlite','*.sqlite-*','*.sqlite3'))
    for path,_,target,_,_ in pending:
        destination=candidate/path.relative_to(APP)
        destination.parent.mkdir(parents=True,exist_ok=True);destination.write_bytes(target)
    source=APP/'quant.db'
    if not source.is_file():raise RuntimeError('Не найдена quant.db. Нужна проверка пути базы; сайт не изменён.')
    db_copy(source,candidate/'quant.db')
    env=os.environ.copy()
    env.update(DATABASE_URL=f'sqlite:///{candidate}/quant.db',UPLOAD_DIR=str(candidate/'smoke-uploads'),
               VAPID_AUTO='0',SMTP_USER='',SMTP_PASSWORD='',LOCAL_AI_URL='',SEMANTIC_REVIEW_ENABLED='0')
    with socket.socket() as sock:
        sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
    with (folder/'runtime-check.log').open('wb') as log:
        child=subprocess.Popen([str(APP/'venv/bin/python'),'-m','uvicorn','main:app','--host','127.0.0.1','--port',str(port),'--lifespan','off'],cwd=candidate,env=env,stdout=log,stderr=log)
        try:check(port,[('/healthz',{200}),('/',{200}),('/login',{200}),('/notifications',{302,303,307}),('/static/packs/v4/tools.js',{200})])
        finally:
            child.terminate()
            try:child.wait(timeout=10)
            except subprocess.TimeoutExpired:child.kill();child.wait()


def main():
    if os.geteuid()!=0 or len(sys.argv)!=2 or not re.fullmatch('[a-f0-9]{40}',sys.argv[1]):
        raise SystemExit('Запустите от root, указав полный хеш выпуска.')
    if socket.gethostname().split('.')[0]!='mtdcxvxamn':
        raise SystemExit('Стоп: нужен новый сервер mtdcxvxamn.')
    os.umask(0o077)
    revision=sys.argv[1]
    git('fetch','--no-tags','https://github.com/ildarchikiziandk-ui/nuvora.git',revision)
    pending=[]
    for name in FILES:
        path=APP/name
        if path.resolve()!=path:raise RuntimeError(f'Неожиданный путь {name}. Сайт не изменён.')
        current=path.read_bytes() if path.exists() else None
        target=git('show',f'{revision}:{name}')
        if name.startswith(('packs/v4/','static/packs/v4/')):
            if current is not None and current!=target:raise RuntimeError(f'{name} уже изменён на сервере. Сайт не изменён.')
        else:
            if current is None:raise RuntimeError(f'Нет {name}. Сайт не изменён.')
            target=merge(current,git('show',f'{BASE}:{name}'),target,name)
        if current==target:continue
        if path.suffix=='.py':compile(target,str(path),'exec')
        parent=path.parent
        while not parent.exists():parent=parent.parent
        metadata=path.stat() if current is not None else parent.stat()
        pending.append((path,current,target,stat.S_IMODE(metadata.st_mode) if current is not None else 0o644,(metadata.st_uid,metadata.st_gid)))
    if not pending:print('Этот пакет Nuvora 4 уже установлен.');return
    folder=Path(tempfile.mkdtemp(prefix='nuvora-v4-backup-',dir='/root'))
    print(f'Проверка и резервная копия: {folder}',flush=True)
    print('Проверяю подготовленную версию на копии базы. Работающий сайт пока не меняется.',flush=True)
    smoke(folder,pending)
    print('Запуск на копии базы: OK. Сохраняю файлы и актуальную базу.',flush=True)
    for path,current,_,_,_ in pending:
        if current is not None:
            backup=folder/'original'/path.relative_to(APP);backup.parent.mkdir(parents=True,exist_ok=True);backup.write_bytes(current)
    (folder/'manifest.json').write_text(json.dumps([{'path':str(p.relative_to(APP)),'existed':c is not None,'mode':m,'uid':o[0],'gid':o[1]} for p,c,_,m,o in pending]))
    # Detect edits made while the cloned app was being checked.
    for path,current,_,_,_ in pending:
        if (path.read_bytes() if path.exists() else None)!=current:raise RuntimeError('За время проверки файлы сайта изменились. Установка остановлена до переключения.')
    applied=[]
    subprocess.run(['systemctl','stop','nuvora'],check=True)
    try:
        db_copy(APP/'quant.db',folder/'quant.db')
        for path,current,target,mode,owner in pending:
            mkdir(path.parent,owner);write(path,target,mode,owner);applied.append((path,current,mode,owner))
        subprocess.run(['systemctl','start','nuvora'],check=True)
        check(8000,[('/healthz',{200}),('/',{200}),('/login',{200}),('/static/packs/v4/tools.js',{200})])
    except BaseException:
        for path,current,mode,owner in reversed(applied):
            if current is None:path.unlink(missing_ok=True)
            else:write(path,current,mode,owner)
        subprocess.run(['systemctl','restart','nuvora'],check=True)
        check(8000,[('/healthz',{200}),('/',{200})])
        print('Прежние файлы восстановлены. Данные не откатывались.',flush=True)
        raise
    print('Готово: оптимизация, новые уведомления и история черновика установлены. Личные данные, ключи и оформление сохранены.')


if __name__=='__main__':main()
