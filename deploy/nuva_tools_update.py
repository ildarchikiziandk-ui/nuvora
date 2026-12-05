"""Nuva tools only: preserve server configuration and never train on the live VPS."""
import http.client,json,os,re,shutil,socket,subprocess,sys
from pathlib import Path
import v4_experience as up

up.KNOWN_RELEASES=('679fc940bb3cb20fbbbcc6a18bc4c983f99c77a9','461bff056990ab170af7c7ddde8db3e68436f0dd','156d66b2f65f96ae33d7f1266475e4ddb565998c','3ccc6436f4ad0d7c56e24383e5e6d691814af53d','077c835f07b15d8d8bb24aa0ba19025c496a8c83')+up.KNOWN_RELEASES
up.FILES=('packs/v3/ai.py','packs/nuva_tools/skills.py','packs/nuva_tools/__init__.py','packs/nuva_tools/web.py','packs/nuva_tools/models.py','packs/nuva_tools/documents.py','packs/nuva_tools/providers.py','packs/nuva_tools/python_runner.py',
          'templates/nuva_tools/workshop.html','static/nuva_tools/workshop.js','templates/packs/v3/ai.html','packs/v3/nuva_model.py')
up.PACKAGE_NAME='Мастерская Нувы'
up.SUCCESS_MESSAGE='Готово: /ai/workshop — Word, презентации и Python. Запуск Python зависит от разрешённой ОС изоляции. Поиск и фото требуют отдельных сервисов. Дообучение не запускалось.'
up.LIVE_CHECKS=[('/healthz',{200}),('/',{200}),('/ai/workshop',{302,303}),('/static/nuva_tools/workshop.js',{200})]
_original_prepare=up.prepare

def prepare(current,target,name,baseline):
    if name=='templates/packs/v3/ai.html' and current is not None:
        if b'href="/ai/workshop"' in current:return current
        anchor=b'{% block content %}'
        if current.count(anchor)!=1:raise RuntimeError('Не найдена точка подключения мастерской. Сайт не изменён.')
        line=next(line for line in target.splitlines(keepends=True) if b'href="/ai/workshop"' in line)
        return current.replace(anchor,anchor+b'\n'+line,1)
    return _original_prepare(current,target,name,baseline)

up.prepare=prepare


def smoke(folder,pending):
    candidate=folder/'candidate'
    shutil.copytree(up.APP,candidate,ignore=shutil.ignore_patterns('.git','venv','.venv','.cache','__pycache__','uploads','data','*.db','*.db-*','*.sqlite','*.sqlite-*','*.sqlite3'))
    for path,_,target,_,_ in pending:
        destination=candidate/path.relative_to(up.APP);destination.parent.mkdir(parents=True,exist_ok=True);destination.write_bytes(target)
    up.db_copy(up.APP/'quant.db',candidate/'quant.db')
    env=os.environ.copy();env.update(DATABASE_URL=f'sqlite:///{candidate}/quant.db',UPLOAD_DIR=str(candidate/'smoke-uploads'),NUVA_ARTIFACT_DIR=str(candidate/'smoke-artifacts'),
        VAPID_AUTO='0',SMTP_USER='',SMTP_PASSWORD='',LOCAL_AI_URL='',SEMANTIC_REVIEW_ENABLED='0',NUVA_VISION_URL='',NUVA_SEARCH_URL='')
    script="""
import main,models,auth,secrets,json
from database import SessionLocal
from starlette.requests import Request
from datetime import datetime
from services import legal
try:
    from services import jurisdictions
except ImportError:jurisdictions=None
with SessionLocal() as db:
    name='tools_check_'+secrets.token_hex(6)
    u=models.User(username=name,name='Runtime check',email=name+'@example.invalid',password='not-used',email_verified=True,is_verified=True,
        pd_consent_at=datetime.utcnow(),public_consent_at=datetime.utcnow(),age_confirmed=True,private_birth_date='2000-01-15',age_policy_version=1,pd_consent_version=legal.CONSENT_VERSION)
    if jurisdictions and hasattr(u,'legal_country'):u.legal_country='RU';u.pd_consent_version=jurisdictions.version('RU')
    db.add(u);db.flush()
    if jurisdictions:jurisdictions.record(db,u,'RU',public=True,transfer=False)
    db.commit();token=auth.start_session(db,u,Request({'type':'http','headers':[],'client':('127.0.0.1',0)}))
    print(json.dumps({'cookie':auth.COOKIE_NAME+'='+token}))
"""
    identity=json.loads(subprocess.check_output([str(up.APP/'venv/bin/python'),'-c',script],cwd=candidate,env=env,timeout=60).decode().strip().splitlines()[-1])
    with socket.socket() as sock:sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
    with (folder/'runtime-check.log').open('wb') as log:
        child=subprocess.Popen([str(up.APP/'venv/bin/python'),'-m','uvicorn','main:app','--host','127.0.0.1','--port',str(port),'--lifespan','off'],cwd=candidate,env=env,stdout=log,stderr=log)
        try:
            up.check(port,up.LIVE_CHECKS)
            conn=http.client.HTTPConnection('127.0.0.1',port,timeout=15)
            try:
                headers={'Host':'nvra.pro','Origin':'http://nvra.pro','Cookie':identity['cookie'],'Content-Type':'application/json'}
                for kind in ('docx','pptx','py'):
                    conn.request('POST','/ai/workshop/document',body=json.dumps({'kind':kind,'title':'Проверка','content':'# Тема\nТекст'}),headers=headers)
                    response=conn.getresponse();raw=response.read()
                    if response.status!=200:raise RuntimeError('Не удалось создать файл на копии базы: '+kind)
                    conn.request('GET',json.loads(raw)['url'],headers=headers);response=conn.getresponse();data=response.read()
                    if response.status!=200 or not data or (kind!='py' and not data.startswith(b'PK')):raise RuntimeError('Не прошла проверка скачивания '+kind)
            finally:conn.close()
        finally:
            child.terminate()
            try:child.wait(timeout=10)
            except subprocess.TimeoutExpired:child.kill();child.wait()

up.smoke=smoke
if __name__=='__main__':
    if os.geteuid()!=0 or socket.gethostname().split('.')[0]!='mtdcxvxamn' or len(sys.argv)!=2 or not re.fullmatch('[a-f0-9]{40}',sys.argv[1]):raise SystemExit('Запустите от root на новом сервере, указав полный SHA.')
    subprocess.run([str(up.APP/'venv/bin/python'),'-m','pip','install','python-docx==1.2.0','python-pptx==1.0.2'],check=True)
    if not shutil.which('bwrap'):
        subprocess.run(['apt-get','update'],check=True);subprocess.run(['apt-get','install','-y','bubblewrap'],check=True)
    up.main()
