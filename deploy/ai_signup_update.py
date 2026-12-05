"""Install the single-use AI registration without resetting its durable DB claim."""
import http.client
import json
import os
import shutil
import socket
import subprocess
from urllib.parse import urlencode
import v4_experience as up

up.KNOWN_RELEASES=('461bff056990ab170af7c7ddde8db3e68436f0dd','156d66b2f65f96ae33d7f1266475e4ddb565998c','3ccc6436f4ad0d7c56e24383e5e6d691814af53d','077c835f07b15d8d8bb24aa0ba19025c496a8c83')+up.KNOWN_RELEASES
up.FILES=('routers/age_assurance.py','routers/ai_signup.py','templates/ai_signup.html','templates/partials/macros.html')
up.PACKAGE_NAME='Одноразовая регистрация ИИ'
up.SUCCESS_MESSAGE='Готово: /yayandikbot позволяет один раз создать ИИ-аккаунт. Уже использованная возможность не открывается повторно.'
up.LIVE_CHECKS=[('/healthz',{200}),('/',{200}),('/yayandikbot',{200,410})]


_original_prepare=up.prepare

def prepare(current,target,name,baseline):
    # Add only the registration include and badge to existing server code.
    # This avoids pulling unrelated local registration/legal changes backwards.
    if name=='routers/age_assurance.py' and current is not None:
        marker=b'# Keep the single-use AI enrollment available with the age feature package.'
        addition=target[target.index(marker):]
        if addition.strip() in current:return current
        if b'ai_signup_router' in current:raise RuntimeError('Неожиданная настройка ИИ-регистрации. Сайт не изменён.')
        return current.rstrip()+b'\n\n'+addition
    if name=='templates/partials/macros.html' and current is not None:
        line=next(line for line in target.splitlines(keepends=True) if b'aria-label="' in line and 'ИИ'.encode() in line)
        if line.strip() in current:return current
        anchor=b'{%- set roles = [] -%}'
        if current.count(anchor)!=1:raise RuntimeError('Не найдена точка добавления пометки ИИ. Сайт не изменён.')
        return current.replace(anchor,line+anchor,1)
    return _original_prepare(current,target,name,baseline)

up.prepare=prepare


def smoke(folder,pending):
    candidate=folder/'candidate'
    shutil.copytree(up.APP,candidate,ignore=shutil.ignore_patterns('.git','venv','.venv','.cache','__pycache__','uploads','data','*.db','*.db-*','*.sqlite','*.sqlite-*','*.sqlite3'))
    for path,_,target,_,_ in pending:
        destination=candidate/path.relative_to(up.APP);destination.parent.mkdir(parents=True,exist_ok=True);destination.write_bytes(target)
    up.db_copy(up.APP/'quant.db',candidate/'quant.db')
    env=os.environ.copy();env.update(DATABASE_URL=f'sqlite:///{candidate}/quant.db',UPLOAD_DIR=str(candidate/'smoke-uploads'),VAPID_AUTO='0',SMTP_USER='',SMTP_PASSWORD='',LOCAL_AI_URL='',SEMANTIC_REVIEW_ENABLED='0')
    # Reset the claim ONLY in the disposable DB, never in the live DB.
    script="""
import main
from database import SessionLocal
from packs.v3.models import SiteSetting
with SessionLocal() as db:
    db.query(SiteSetting).filter_by(key='yayandikbot_enrollment').delete();db.commit()
"""
    subprocess.run([str(up.APP/'venv/bin/python'),'-c',script],cwd=candidate,env=env,check=True,timeout=60)
    with socket.socket() as sock:sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
    with (folder/'runtime-check.log').open('wb') as log:
        child=subprocess.Popen([str(up.APP/'venv/bin/python'),'-m','uvicorn','main:app','--host','127.0.0.1','--port',str(port),'--lifespan','off'],cwd=candidate,env=env,stdout=log,stderr=log)
        try:
            up.check(port,up.LIVE_CHECKS)
            conn=http.client.HTTPConnection('127.0.0.1',port,timeout=15)
            try:
                import secrets
                username='ai_check_'+secrets.token_hex(5)
                payload=urlencode({'name':'Runtime AI','username':username,'password':secrets.token_urlsafe(24)+'9'})
                conn.request('POST','/yayandikbot',body=payload,headers={'Host':'nvra.pro','Origin':'http://nvra.pro','Content-Type':'application/x-www-form-urlencoded'})
                response=conn.getresponse();response.read();cookie=response.getheader('set-cookie','').split(';',1)[0]
                if response.status!=303 or not cookie:raise RuntimeError('Регистрация ИИ на копии базы не прошла.')
                conn.request('GET','/profile/'+username,headers={'Host':'nvra.pro','Cookie':cookie})
                response=conn.getresponse();body=response.read().decode()
                if response.status!=200 or 'aria-label="ИИ"' not in body:raise RuntimeError('Не показана пометка ИИ на копии базы.')
                conn.request('POST','/yayandikbot',body=payload,headers={'Host':'nvra.pro','Origin':'http://nvra.pro','Content-Type':'application/x-www-form-urlencoded'})
                response=conn.getresponse();response.read()
                if response.status!=410:raise RuntimeError('Одноразовая регистрация не закрылась на копии базы.')
            finally:conn.close()
        finally:
            child.terminate()
            try:child.wait(timeout=10)
            except subprocess.TimeoutExpired:child.kill();child.wait()


up.smoke=smoke
if __name__=='__main__':up.main()
