"""Install the cumulative Nuvora 4 experience package, preserving local server changes."""
import http.client
import hashlib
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
KNOWN_RELEASES = ('824ad95bf0851fdcf388681302f5150ce2f84993',
                  'e0531595c94c27158b52dcf0a372a27c23972da9', BASE)
SIGNATURES = ('packs/v4/__init__.py', 'static/packs/v4/tools.js')
# Exact server snapshot supplied by the owner; every fix is included in this release.
# Unknown variants still go through conflict-protected merging.
RECONCILED_SERVER_FILES = {
    'static/packs/v3/events.js': 'b9dd1a5091acb852563bc485ae9ef449f2bbcf0418f26754c6c67907a20ac154',
}
FILES = ('database.py', 'migrations.py', 'routers/feed.py', 'routers/messages.py', 'routers/notifications.py',
         'services/feed.py', 'services/recommend.py', 'static/js/app.js', 'templates/notifications.html',
         'packs/v4/__init__.py', 'static/packs/v4/tools.js', 'auth.py', 'templates/partials/macros.html',
         'packs/v4/perspectives.py', 'static/packs/v3/motion.js', 'static/packs/v4/motion.js',
         'static/packs/v4/interface.css', 'static/packs/v3/snow.js', 'static/packs/v3/events.js', 'templates/v4/home_entry.html', 'templates/v4/perspectives.html',
         'templates/v4/perspective.html', 'templates/v4/perspective_reports.html')


PACKAGE_NAME = 'Nuvora 4'
SUCCESS_MESSAGE = 'Готово: Ракурсы, бережные анимации и оптимизация карточек установлены. Личные данные, ключи и оформление сохранены.'
LIVE_CHECKS = [('/healthz',{200}),('/',{200}),('/login',{200}),('/static/packs/v4/tools.js',{200}),('/static/packs/v4/motion.js',{200}),('/perspectives',{302,303,307})]


def git(*args):
    return subprocess.check_output(['git', '-c', f'safe.directory={APP}', '-C', str(APP), *args])



def revision_file(revision, name):
    probe=subprocess.run(['git','-c',f'safe.directory={APP}','-C',str(APP),
                          'show',f'{revision}:{name}'],capture_output=True)
    return probe.stdout if probe.returncode==0 else None


def installed_base():
    """Recognise atomically installed releases, independent of the old Git HEAD."""
    for revision in KNOWN_RELEASES:
        matched=True
        for name in SIGNATURES:
            path=APP/name
            body=revision_file(revision,name)
            if body is None or not path.is_file() or path.is_symlink() or path.read_bytes()!=body:
                matched=False;break
        if matched:return revision
    return BASE


def prepare(current, target, name, baseline):
    if current==target:return target
    if current is not None and hashlib.sha256(current).hexdigest()==RECONCILED_SERVER_FILES.get(name):
        return target
    # An exact published file has no private modifications to lose. This also
    # supports cumulative installation over a partially older set of files.
    for revision in KNOWN_RELEASES:
        original=revision_file(revision,name)
        if original is not None and current==original:return target
    original=revision_file(baseline,name)
    if current is None:
        if original is not None and not name.startswith(('packs/v4/', 'static/packs/v4/')):
            raise RuntimeError(f'Нет {name}. Сайт не изменён.')
        return target
    if original is None:
        raise RuntimeError(f'Новый файл {name} уже существует с другими правками. Сайт не изменён.')
    return merge(current,original,target,name)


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


def check(port, paths, deadline=40, headers=None):
    until=time.monotonic()+deadline
    while time.monotonic()<until:
        connection=http.client.HTTPConnection('127.0.0.1',port,timeout=3)
        try:
            for path, statuses in paths:
                connection.request('GET',path,headers={'Host':'nvra.pro', **(headers or {})})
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
    # Synthetic account and question are created ONLY inside the cloned database.
    # Authenticated template checks catch problems hidden behind a login redirect.
    seed_script = """
import main, models, auth, secrets, json
from database import SessionLocal
from datetime import datetime
from services import age_assurance
from packs.v4.perspectives import Question
from starlette.requests import Request
with SessionLocal() as db:
    name='smoke_'+secrets.token_hex(8)
    u=models.User(username=name,name='Runtime check',email=name+'@example.invalid',password='not-used',
        email_verified=True,is_verified=True,pd_consent_at=datetime.utcnow(),public_consent_at=datetime.utcnow(),
        age_confirmed=True,private_birth_date='2000-01-15',age_policy_version=age_assurance.POLICY_VERSION)
    db.add(u);db.flush()
    q=Question(user_id=u.id,title='Проверка подготовленной версии',context='Только в копии базы.')
    db.add(q);db.commit();qid=q.id
    request=Request({'type':'http','headers':[], 'client':('127.0.0.1',0)})
    token=auth.start_session(db,u,request)
    print(json.dumps({'cookie':auth.COOKIE_NAME+'='+token,'qid':qid}))
"""
    seeded=subprocess.check_output([str(APP/'venv/bin/python'),'-c',seed_script],cwd=candidate,env=env,timeout=60)
    identity=json.loads(seeded.decode().strip().splitlines()[-1])
    with socket.socket() as sock:
        sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
    with (folder/'runtime-check.log').open('wb') as log:
        child=subprocess.Popen([str(APP/'venv/bin/python'),'-m','uvicorn','main:app','--host','127.0.0.1','--port',str(port),'--lifespan','off'],cwd=candidate,env=env,stdout=log,stderr=log)
        try:
            check(port,[('/healthz',{200}),('/',{200}),('/login',{200}),('/notifications',{302,303,307}),('/static/packs/v4/tools.js',{200}),('/static/packs/v4/motion.js',{200}),('/perspectives',{302,303,307})])
            check(port,[('/perspectives',{200}),(f"/perspectives/{identity['qid']}",{200})],headers={'Cookie':identity['cookie']})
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
    baseline=installed_base()
    print(f'Исходная установленная версия: {baseline[:7]}',flush=True)
    pending=[]
    for name in FILES:
        path=APP/name
        if path.resolve()!=path:raise RuntimeError(f'Неожиданный путь {name}. Сайт не изменён.')
        current=path.read_bytes() if path.exists() else None
        target=git('show',f'{revision}:{name}')
        target=prepare(current,target,name,baseline)
        if current==target:continue
        if path.suffix=='.py':compile(target,str(path),'exec')
        parent=path.parent
        while not parent.exists():parent=parent.parent
        metadata=path.stat() if current is not None else parent.stat()
        pending.append((path,current,target,stat.S_IMODE(metadata.st_mode) if current is not None else 0o644,(metadata.st_uid,metadata.st_gid)))
    if not pending:print(f'Пакет {PACKAGE_NAME} уже установлен.');return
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
        check(8000,LIVE_CHECKS)
    except BaseException:
        for path,current,mode,owner in reversed(applied):
            if current is None:path.unlink(missing_ok=True)
            else:write(path,current,mode,owner)
        subprocess.run(['systemctl','restart','nuvora'],check=True)
        check(8000,[('/healthz',{200}),('/',{200})])
        print('Прежние файлы восстановлены. Данные не откатывались.',flush=True)
        raise
    print(SUCCESS_MESSAGE)


if __name__=='__main__':main()
