"""Install shared in-page controls without replacing private registration templates."""
import http.client
import os
import shutil
import socket
import subprocess

import v4_experience as up

up.FILES = ('packs/forms/__init__.py', 'static/packs/forms/controls.js', 'static/packs/forms/controls.css')
up.PACKAGE_NAME = 'Регистрация и выбор Nuvora'
up.SUCCESS_MESSAGE = 'Готово: поэтапная регистрация и окна выбора Nuvora установлены. Серверные поля и согласия сохранены.'
up.LIVE_CHECKS = [('/healthz',{200}),('/',{200}),('/register',{200}),
                  ('/static/packs/forms/controls.js',{200}),('/static/packs/forms/controls.css',{200})]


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
    with socket.socket() as sock:
        sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
    with (folder/'runtime-check.log').open('wb') as log:
        child=subprocess.Popen([str(up.APP/'venv/bin/python'),'-m','uvicorn','main:app','--host','127.0.0.1','--port',str(port),'--lifespan','off'],cwd=candidate,env=env,stdout=log,stderr=log)
        try:
            up.check(port,up.LIVE_CHECKS)
            connection=http.client.HTTPConnection('127.0.0.1',port,timeout=10)
            try:
                connection.request('GET','/register',headers={'Host':'nvra.pro'})
                response=connection.getresponse();body=response.read()
                if response.status!=200 or not all(path.encode() in body for path in ('packs/forms/controls.js','packs/forms/controls.css')):
                    raise RuntimeError('Регистрация не подключила новые элементы выбора. Рабочий сайт не изменён.')
            finally:connection.close()
        finally:
            child.terminate()
            try:child.wait(timeout=10)
            except subprocess.TimeoutExpired:child.kill();child.wait()


up.smoke=smoke
if __name__=='__main__':up.main()
