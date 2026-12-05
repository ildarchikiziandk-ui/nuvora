"""Install explainable age estimates without changing registration or stored dates."""
import http.client
from urllib.parse import urlencode
import json
import os
import shutil
import socket
import subprocess
import v4_experience as up

up.KNOWN_RELEASES=('156d66b2f65f96ae33d7f1266475e4ddb565998c','3ccc6436f4ad0d7c56e24383e5e6d691814af53d','077c835f07b15d8d8bb24aa0ba19025c496a8c83',)+up.KNOWN_RELEASES
up.FILES=('templates/connection_check.html','templates/age_assurance.html','routers/settings.py','routers/posts.py','routers/stories.py','services/age_assurance.py','services/age_evidence.py','routers/age_assurance.py','templates/age_reviews_v2.html')
up.PACKAGE_NAME='Оценка возраста'
up.SUCCESS_MESSAGE='Готово: предполагаемый возраст, диапазоны и основания доступны в Админка → Проверка возраста. Автоматической блокировки нет.'
up.LIVE_CHECKS=[('/connection-check',{200}),('/healthz',{200}),('/',{200}),('/admin/age-reviews',{403})]


def smoke(folder,pending):
    candidate=folder/'candidate'
    shutil.copytree(up.APP,candidate,ignore=shutil.ignore_patterns('.git','venv','.venv','.cache','__pycache__','uploads','data','*.db','*.db-*','*.sqlite','*.sqlite-*','*.sqlite3'))
    for path,_,target,_,_ in pending:
        destination=candidate/path.relative_to(up.APP)
        destination.parent.mkdir(parents=True,exist_ok=True);destination.write_bytes(target)
    up.db_copy(up.APP/'quant.db',candidate/'quant.db')
    env=os.environ.copy()
    env.update(DATABASE_URL=f'sqlite:///{candidate}/quant.db',UPLOAD_DIR=str(candidate/'smoke-uploads'),
               VAPID_AUTO='0',SMTP_USER='',SMTP_PASSWORD='',LOCAL_AI_URL='',SEMANTIC_REVIEW_ENABLED='0')
    script='''
import main,models,auth,secrets,json,hashlib
from database import SessionLocal
from services import age_assurance as ages,legal
from starlette.requests import Request
from datetime import datetime
try:
    from services import jurisdictions
except ImportError:
    jurisdictions=None
with SessionLocal() as db:
    name='age_smoke_'+secrets.token_hex(6)
    u=models.User(username=name,name='Runtime check',email=name+'@example.invalid',password='not-used',
        is_moderator=True,email_verified=True,is_verified=True,pd_consent_at=datetime.utcnow(),
        public_consent_at=datetime.utcnow(),age_confirmed=True,private_birth_date='',age_policy_version=0,
        pd_consent_version=legal.CONSENT_VERSION)
    if jurisdictions and hasattr(u,'legal_country'):
        u.legal_country='RU';u.pd_consent_version=jurisdictions.version('RU')
    db.add(u);db.flush()
    if jurisdictions:jurisdictions.record(db,u,'RU',public=True,transfer=False)
    db.commit()
    request=Request({'type':'http','headers':[], 'client':('127.0.0.1',0)})
    token=auth.start_session(db,u,request)
    print(json.dumps({'cookie':auth.COOKIE_NAME+'='+token,'username':name}))
'''
    seeded=subprocess.check_output([str(up.APP/'venv/bin/python'),'-c',script],cwd=candidate,env=env,timeout=60)
    identity=json.loads(seeded.decode().strip().splitlines()[-1])
    with socket.socket() as sock:
        sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
    with (folder/'runtime-check.log').open('wb') as log:
        child=subprocess.Popen([str(up.APP/'venv/bin/python'),'-m','uvicorn','main:app','--host','127.0.0.1','--port',str(port),'--lifespan','off'],cwd=candidate,env=env,stdout=log,stderr=log)
        try:
            up.check(port,up.LIVE_CHECKS)
            connection=http.client.HTTPConnection('127.0.0.1',port,timeout=10)
            try:
                connection.request('POST','/post/create',body=urlencode({'content':'Мне 10 лет, я 2016 года рождения и сегодня у меня день рождения'}),headers={
                    'Host':'nvra.pro','Cookie':identity['cookie'],'Origin':'http://nvra.pro',
                    'Content-Type':'application/x-www-form-urlencoded','X-Requested-With':'fetch'})
                published=connection.getresponse();published.read()
                if published.status!=200:
                    raise RuntimeError('Не прошла настоящая публикация старого аккаунта на копии базы: HTTP '+str(published.status))
                connection.request('GET','/admin/age-reviews?username='+identity['username'],headers={'Host':'nvra.pro','Cookie':identity['cookie']})
                response=connection.getresponse();body=response.read().decode()
                if response.status!=200 or not all(text in body for text in ('Предполагаемый возраст','10 лет','ограниченная')):
                    raise RuntimeError('Не прошла проверка предполагаемого возраста на копии базы. Рабочий сайт не изменён.')
            finally:connection.close()
        finally:
            child.terminate()
            try:child.wait(timeout=10)
            except subprocess.TimeoutExpired:child.kill();child.wait()


up.smoke=smoke
if __name__=='__main__':up.main()
