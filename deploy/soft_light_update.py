"""Scoped warm design + Pro installation. Preserve private templates, DB and billing data."""
import http.client
import json
import os
from pathlib import Path
import shutil
import socket
import sqlite3
from html import escape
import subprocess

import v4_experience as up

BASE='a173227b51917ae90aa0527a85df9aed7cab7d5f'
RENAMES=('templates/gifts.html','templates/packs/v3/admin_certs.html','templates/packs/v3/admin_site.html',
 'templates/packs/v3/admin_user.html','templates/packs/v3/advent.html','templates/packs/v3/maslenitsa.html',
 'templates/packs/v3/turnir.html','templates/partials/macros.html','templates/plus.html')
RENAMES += ('packs/v3/site.py', 'packs/v3/chat_games.py', 'packs/v3/payments.py', 'packs/v3/certificates.py', 'packs/v3/nuva_model.py', 'packs/v3/models.py', 'packs/v3/admin_more.py', 'packs/v3/events.py', 'packs/v3/growth.py', 'packs/v3/estatus.py', 'packs/v3/admin_plus.py', 'packs/v3/__init__.py', 'services/handles.py', 'services/legal.py', 'services/plus.py', 'services/prefs.py', 'services/gamification.py', 'services/social.py', 'routers/profile.py', 'routers/settings.py', 'routers/extras.py')
RENAMES += ('templates/admin.html', 'templates/profile.html', 'templates/shop.html', 'templates/terms.html', 'static/packs/v3/estatus.js', 'static/packs/v3/v3.js')
LABELS = [('Nuvora+', 'Nuvora Pro'), ('Nuvora Plus', 'Nuvora Pro'), ('Подарить Plus', 'Подарить Pro'), ('Выдать Plus', 'Выдать Pro'), ('Снять Plus', 'Снять Pro'), ('Plus-пользователям', 'Pro-пользователям'), ('с PLUS', 'с Pro'), (' · Plus', ' · Pro')]
up.BASE=BASE
up.KNOWN_RELEASES=(BASE,'305d48f')
up.FILES=('packs/pro/__init__.py','packs/z_design/__init__.py','static/packs/z_design/design.css',
 'static/packs/z_design/design.js','static/packs/z_design/pro.js','static/brand/nuvora.svg','static/brand/nuvora-mark.png',
 'static/fonts/nunito-wght.woff2','static/fonts/OFL-Nunito.txt','templates/pro/glass.html',
 'templates/pro/composer.html','templates/pro/settings.html','templates/pro/workspace.html','templates/pro/editor.html',
 'packs/forms/__init__.py','static/packs/forms/controls.js','static/packs/forms/controls.css',*RENAMES)
up.PACKAGE_NAME='Nuvora: Тихий свет и Pro'
up.SUCCESS_MESSAGE='Готово: новый дизайн, регулируемое стекло, окна выбора и Nuvora Pro установлены. Подписки и личные данные сохранены.'
up.LIVE_CHECKS=[('/healthz',{200}),('/',{200}),('/register',{200}),('/plus',{200}),
 ('/static/packs/z_design/design.css',{200}),('/static/brand/nuvora.svg',{200}),('/pro/workspace',{302,303,307})]
original_prepare=up.prepare

def prepare(current,target,name,baseline):
    if name in RENAMES and current is not None:
        # Only the authorized subscription labels are changed. All other private
        # registration/age/country/moderation template edits remain byte-for-byte.
        for old,new in LABELS:current=current.replace(old.encode(),new.encode())
        return current.replace(b'>PLUS<',b'>PRO<')
    if current is None:return target
    return original_prepare(current,target,name,BASE)
up.prepare=prepare
up.installed_base=lambda:BASE


def smoke(folder,pending):
    candidate=folder/'candidate'
    shutil.copytree(up.APP,candidate,ignore=shutil.ignore_patterns('.git','venv','.venv','.cache','__pycache__','uploads','data','*.db','*.db-*','*.sqlite','*.sqlite-*','*.sqlite3'))
    for path,_,target,_,_ in pending:
        dest=candidate/path.relative_to(up.APP);dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(target)
    up.db_copy(up.APP/'quant.db',candidate/'quant.db')
    env={**os.environ,'DATABASE_URL':f'sqlite:///{candidate}/quant.db','UPLOAD_DIR':str(candidate/'smoke-uploads'),
         'VAPID_AUTO':'0','SMTP_USER':'','SMTP_PASSWORD':'','LOCAL_AI_URL':'','SEMANTIC_REVIEW_ENABLED':'0',
         'NUVA_ARTIFACT_DIR':str(folder/'smoke-artifacts')}
    seed="""
import main,models,auth,secrets,json
from database import SessionLocal
from datetime import datetime
from services import age_assurance
from starlette.requests import Request
with SessionLocal() as db:
    # Only the cloned database: maintenance must not hide the pages under test.
    from packs.v3 import site
    site.put(db,'maintenance',False)
    name='smoke_'+secrets.token_hex(8)
    u=models.User(username=name,name='Проверка',email=name+'@example.invalid',password='not-used',
      is_owner=True,email_verified=True,is_verified=True,pd_consent_at=datetime.utcnow(),public_consent_at=datetime.utcnow(),
      age_confirmed=True,private_birth_date='2000-01-15',age_policy_version=age_assurance.POLICY_VERSION)
    db.add(u);db.commit()
    request=Request({'type':'http','headers':[],'client':('127.0.0.1',0)})
    token=auth.start_session(db,u,request)
    print(json.dumps({'cookie':auth.COOKIE_NAME+'='+token}))
"""
    result=subprocess.check_output([str(up.APP/'venv/bin/python'),'-c',seed],cwd=candidate,env=env,timeout=60)
    cookie=json.loads(result.decode().strip().splitlines()[-1])['cookie']
    with socket.socket() as sock:sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
    with (folder/'runtime-check.log').open('wb') as log:
        child=subprocess.Popen([str(up.APP/'venv/bin/python'),'-m','uvicorn','main:app','--host','127.0.0.1','--port',str(port),'--lifespan','off'],cwd=candidate,env=env,stdout=log,stderr=log)
        try:
            up.check(port,[('/healthz',{200}),('/',{200}),('/register',{200}),('/plus',{200}),('/static/packs/z_design/design.css',{200}),('/static/brand/nuvora.svg',{200}),('/pro/workspace',{302,303,307})])
            up.check(port,[('/settings?section=appearance',{200}),('/pro/workspace',{200}),('/plus',{200})],headers={'Cookie':cookie})
            c=http.client.HTTPConnection('127.0.0.1',port,timeout=15)
            try:
                c.request('GET','/',headers={'Host':'nvra.pro','Cookie':cookie});response=c.getresponse();body=response.read()
                if response.status!=200 or b'packs/z_design/design.css' not in body or b'packs/forms/controls.js' not in body:
                    raise RuntimeError('Подготовленный сайт не подключил оформление или окна выбора. Рабочие файлы не изменены.')
            finally:c.close()
        finally:
            child.terminate()
            try:child.wait(timeout=10)
            except subprocess.TimeoutExpired:child.kill();child.wait()
up.smoke=smoke


def maintenance_settings(database):
    with sqlite3.connect(f'file:{database}?mode=ro',uri=True) as db:
        rows=dict(db.execute("SELECT key,value FROM v3_site_settings WHERE key IN ('maintenance','maintenance_text')"))
    return (json.loads(rows.get('maintenance','false')) is True,
            json.loads(rows.get('maintenance_text',json.dumps('Идут технические работы. Скоро вернёмся!'))))


def check_maintenance(port,message):
    connection=http.client.HTTPConnection('127.0.0.1',port,timeout=10)
    try:
        connection.request('GET','/',headers={'Host':'nvra.pro'})
        response=connection.getresponse();body=response.read().decode('utf-8',errors='replace')
        if response.status!=503 or '<h2>Nuvora</h2>' not in body or '<p>'+escape(str(message))+'</p>' not in body:
            raise RuntimeError(f'Вместо ожидаемой страницы техработ получен HTTP {response.status}.')
    finally:connection.close()


def main():
    # Do not change the live maintenance setting or accept arbitrary HTTP 503s.
    enabled,message=maintenance_settings(up.APP/'quant.db')
    original_check=up.check
    if enabled:
        print('На рабочем сайте включены техработы. Проверка копии откроет страницы только в копии базы.',flush=True)
        up.LIVE_CHECKS=[('/healthz',{200}),('/login',{200}),('/static/packs/z_design/design.css',{200}),('/static/brand/nuvora.svg',{200})]
        def checked(port,paths,*args,**kwargs):
            if port==8000:
                paths=[(path,{503} if path=='/' else statuses) for path,statuses in paths]
            original_check(port,paths,*args,**kwargs)
            if port==8000:check_maintenance(port,message)
        up.check=checked
    try:up.main()
    finally:up.check=original_check


if __name__=='__main__':main()
