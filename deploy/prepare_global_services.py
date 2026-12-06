"""Stage optional local services, probe real inference, then switch with rollback.
Run on the Nuvora VPS after the scoped code installer. Does not publish an announcement.
"""
import argparse,hashlib,http.client,json,os,pwd,grp,secrets,shutil,socket,subprocess,sys,time,urllib.request
from pathlib import Path
APP=Path('/opt/nuvora')
LLAMA_REV='2ed8d0971bdc7b488dd58d21fd6ce1a0dc2b5737'
QWEN_REV='f6d5376be1edb4d416d56da11e5397a961aca8ae'
QWEN_FILE='Qwen3.5-2B-Q4_K_M.gguf'
QWEN_SHA='aaf42c8b7c3cab2bf3d69c355048d4a0ee9973d48f16c731c0520ee914699223'

def run(*args,**kw):return subprocess.run(list(map(str,args)),check=True,**kw)

def stage(name):
    base=APP/'data'/name;base.mkdir(parents=True,exist_ok=True);os.chmod(base,0o755)
    root=base/(time.strftime('%Y%m%d-%H%M%S')+'-'+secrets.token_hex(4))
    root.mkdir(parents=True,mode=0o755);os.chmod(root,0o755);return root

def resources(ram_gb,disk_gb):
    values={k:int(v.split()[0]) for k,v in (line.split(':',1) for line in Path('/proc/meminfo').read_text().splitlines())}
    if values['MemAvailable']<ram_gb*1024**2 or shutil.disk_usage(APP).free<disk_gb*1024**3:
        raise RuntimeError(f'Нужно свободно {ram_gb} ГБ памяти и {disk_gb} ГБ диска. Действующие службы не меняются.')

def port():
    with socket.socket() as sock:sock.bind(('127.0.0.1',0));return sock.getsockname()[1]

def request(port,path='/health',payload=None,token=None,timeout=120):
    headers={'Content-Type':'application/json'}
    if token:headers['Authorization']='Bearer '+token
    connection=http.client.HTTPConnection('127.0.0.1',port,timeout=timeout)
    try:
        connection.request('POST' if payload is not None else 'GET',path,json.dumps(payload) if payload is not None else None,headers)
        response=connection.getresponse();body=response.read(262145)
        if response.status!=200 or len(body)>262144:raise RuntimeError('Служба не прошла проверку HTTP '+str(response.status))
        return json.loads(body)
    finally:connection.close()

def wait(port,child=None,path="/health"):
    for _ in range(120):
        if child is not None and child.poll() is not None:raise RuntimeError('Проверяемая служба остановилась; см. stage.log')
        try:request(port,path,timeout=2);return
        except (OSError,ValueError,RuntimeError):time.sleep(1)
    raise RuntimeError('Истекло время запуска службы')

def atomic(path,body,mode=0o644,gid=None):
    path.parent.mkdir(parents=True,exist_ok=True)
    temp=path.with_name(path.name+'.new-'+secrets.token_hex(3));temp.write_bytes(body)
    os.chmod(temp,mode)
    if gid is not None:os.chown(temp,0,gid)
    os.replace(temp,path)

def switch(unit,path,body,check,config=None):
    paths=[path]+([config[0]] if config else [])
    previous={p:(p.read_bytes(),p.stat().st_mode&0o777,p.stat().st_gid) if p.exists() else None for p in paths}
    active=subprocess.run(['systemctl','is-active','--quiet',unit]).returncode==0
    try:
        if active:run('systemctl','stop',unit)
        atomic(path,body)
        run('systemctl','daemon-reload');run('systemctl','start',unit);check()
        if config:atomic(config[0],config[1],config[2],config[3])
    except BaseException:
        subprocess.run(['systemctl','stop',unit])
        for p,old in previous.items():
            if old:atomic(p,old[0],old[1],old[2])
            else:p.unlink(missing_ok=True)
        run('systemctl','daemon-reload')
        if active:run('systemctl','start',unit)
        raise
    run('systemctl','enable',unit)

def download(url,path,sha,size):
    digest=hashlib.sha256();written=0
    temp=path.with_suffix('.partial')
    with urllib.request.urlopen(url,timeout=60) as source,temp.open('wb') as out:
        while True:
            block=source.read(1024*1024)
            if not block:break
            written+=len(block)
            if written>size:raise RuntimeError('Модель больше ожидаемой')
            digest.update(block);out.write(block)
    if written!=size or digest.hexdigest()!=sha:raise RuntimeError('Контрольная сумма модели не совпала')
    os.replace(temp,path);os.chmod(path,0o644)

def nuva():
    resources(4,6);root=stage('ai-global');source=root/'llama.cpp'
    run('apt-get','install','-y','git','cmake','build-essential','libgomp1')
    run('git','init',source);run('git','-C',source,'remote','add','origin','https://github.com/ggml-org/llama.cpp.git')
    run('git','-C',source,'fetch','--depth','1','origin',LLAMA_REV);run('git','-C',source,'checkout','--detach','FETCH_HEAD')
    run('cmake','-S',source,'-B',source/'build','-DBUILD_SHARED_LIBS=OFF','-DGGML_NATIVE=OFF','-DLLAMA_CURL=OFF')
    run('cmake','--build',source/'build','--target','llama-server','-j','2')
    (root/'bin').mkdir(mode=0o755);os.chmod(root/'bin',0o755)
    binary=root/'bin/llama-server';shutil.copy2(source/'build/bin/llama-server',binary);os.chmod(binary,0o755)
    model=root/QWEN_FILE
    download(f'https://huggingface.co/unsloth/Qwen3.5-2B-GGUF/resolve/{QWEN_REV}/{QWEN_FILE}',model,QWEN_SHA,1280835840)
    args=[str(binary),'-m',str(model),'--host','127.0.0.1','--port','PORT','-c','4096','-t','4','--parallel','1','--alias','nuva','--jinja']
    trial=port();cmd=[str(trial) if a=='PORT' else a for a in args]
    def smoke(p):
        wait(p)
        data=request(p,'/v1/chat/completions',{'model':'nuva','messages':[{'role':'system','content':'Ты Нува, помощник Nuvora. Отвечай кратко на русском языке.'},{'role':'user','content':'Представься одним предложением.'}],'max_tokens':96,'temperature':0,'chat_template_kwargs':{'enable_thinking':False}})
        text=data['choices'][0]['message']['content']
        if not text or not any('А'<=c<='я' for c in text):raise RuntimeError('Проверка русского ответа не пройдена')
    with (root/'stage.log').open('wb') as log:
        child=subprocess.Popen(cmd,stdout=log,stderr=log)
        try:wait(trial,child);smoke(trial)
        finally:
            child.terminate()
            try:child.wait(timeout=10)
            except subprocess.TimeoutExpired:child.kill();child.wait()
    unit=('[Service]\nExecStart=\nExecStart='+' '.join('8090' if a=='PORT' else a for a in args)+'\nMemoryHigh=4G\nMemoryMax=5G\nCPUQuota=400%\n').encode()
    switch('nuvora-ai',Path('/etc/systemd/system/nuvora-ai.service.d/90-global.conf'),unit,lambda:smoke(8090))
    # Existing app points to the same loopback URL and alias; no secrets or chats leave the VPS.
    atomic(root/'manifest.json',json.dumps({'model':'Qwen3.5-2B','revision':QWEN_REV,'sha256':QWEN_SHA,'llama_cpp':LLAMA_REV}).encode())
    print('Нува 2B запущена и ответила на русском. Это новая базовая модель, не результат дообучения.',flush=True)

def translator():
    resources(9,28);root=stage('translation-global');here=Path(__file__).resolve().parent
    run('apt-get','install','-y','python3-venv','libgomp1')
    if subprocess.run(['id','nuvora-translator'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL).returncode:
        run('useradd','--system','--user-group','--home-dir','/opt/nuvora-translator','--shell','/usr/sbin/nologin','nuvora-translator')
    run(sys.executable,'-m','venv',root/'venv');python=root/'venv/bin/python'
    run(python,'-m','pip','install','--only-binary=:all:','--index-url','https://download.pytorch.org/whl/cpu','torch==2.9.1')
    run(python,'-m','pip','install','--only-binary=sentencepiece,ctranslate2,tokenizers','-r',here/'local_translator/requirements.txt')
    for name in ['server.py','prepare_madlad.py']:shutil.copy2(here/'local_translator'/name,root/name)
    run('systemd-run','--unit','nuvora-translation-prepare-'+secrets.token_hex(4),'--wait','--pipe','--collect','-p','Nice=15','-p','CPUQuota=200%','-p','MemoryHigh=9G','-p','MemoryMax=10G',python,root/'prepare_madlad.py')
    token=secrets.token_urlsafe(48);gid=grp.getgrnam('nuvora-translator').gr_gid
    atomic(root/'token',token.encode(),0o640,gid)
    # World-readable model/program files; credential remains group-readable only.
    for p in root.rglob('*'):
        if p.name!='token' and not p.is_symlink():os.chmod(p,0o755 if p.is_dir() else (0o755 if os.access(p,os.X_OK) else 0o644))
    trial=port()
    def smoke(p):
        wait(p)
        result=request(p,'/translate',{'texts':['Привет! Сохрани NVPH0000TOKEN.'],'sourceLanguageCode':'ru','targetLanguageCode':'en'},token,190)
        text=result['translations'][0]['text']
        if not text.strip() or text.count('NVPH0000TOKEN')!=1:raise RuntimeError('Переводчик не сохранил служебную вставку')
    with (root/'stage.log').open('wb') as log:
        child=subprocess.Popen([str(python),str(root/'server.py')],env={**os.environ,'TRANSLATOR_PORT':str(trial)},stdout=log,stderr=log)
        try:wait(trial,child);smoke(trial)
        finally:
            child.terminate()
            try:child.wait(timeout=10)
            except subprocess.TimeoutExpired:child.kill();child.wait()
    unit=f'''[Unit]
Description=Nuvora local MADLAD translation
After=network.target
[Service]
User=nuvora-translator
Group=nuvora-translator
WorkingDirectory={root}
ExecStart={python} {root}/server.py
Environment=HF_HUB_OFFLINE=1 USE_TORCH=0 USE_TF=0 TOKENIZERS_PARALLELISM=false OMP_NUM_THREADS=2
MemoryHigh=4G
MemoryMax=5G
CPUQuota=200%
Nice=10
Restart=on-failure
NoNewPrivileges=yes
ProtectSystem=strict
ProtectHome=yes
PrivateTmp=yes
RestrictAddressFamilies=AF_INET AF_INET6 AF_UNIX
IPAddressDeny=any
IPAddressAllow=localhost
UMask=0077
[Install]
WantedBy=multi-user.target
'''.encode()
    settings={'provider':'local','local_token':token,'global_daily':1000000,'user_daily':100000,'model_version':'madlad400-fa184c6-int8'}
    switch('nuvora-translator',Path('/etc/systemd/system/nuvora-translator.service'),unit,lambda:smoke(8092),
           (Path('/etc/nuvora-translator.json'),json.dumps(settings).encode(),0o640,grp.getgrnam('nuvora').gr_gid))
    print('Локальный переводчик подключён. Машинный перевод требует языковой проверки.',flush=True)

def search():
    resources(1,3);root=stage('search-global');here=Path(__file__).resolve().parent
    pointer=APP/'data/search-global/active.json'
    previous=json.loads(pointer.read_text()) if pointer.exists() else None
    run('apt-get','install','-y','docker.io','docker-compose-v2')
    runtime=root/'runtime';runtime.mkdir(mode=0o755);os.chmod(runtime,0o755)
    settings=(here/'search/settings.example.yml').read_text().replace('REPLACE_WITH_RANDOM_SECRET',secrets.token_urlsafe(48)).replace('default_lang: ru','default_lang: en')
    atomic(runtime/'settings.yml',settings.encode())
    trial=port();compose=(here/'search/compose.yml').read_text().replace('127.0.0.1:8888:',f'127.0.0.1:{trial}:')
    atomic(root/'compose.yml',compose.encode())
    project='nuvora-search-'+secrets.token_hex(4)
    run('docker','compose','-p',project,'-f',root/'compose.yml','up','-d')
    try:
        until=time.monotonic()+120;data=None
        while time.monotonic()<until:
            try:
                connection=http.client.HTTPConnection('127.0.0.1',trial,timeout=20)
                connection.request('GET','/search?q=OpenStreetMap&format=json&language=en&safesearch=2')
                response=connection.getresponse();raw=response.read(1500001);connection.close()
                if response.status==200 and len(raw)<=1500000:
                    data=json.loads(raw)
                    if data.get('results'):break
            except (OSError,ValueError):pass
            time.sleep(2)
        else:raise RuntimeError('Внешний поиск не дал результатов. Старые настройки сайта сохранены.')
        path=APP/'.env';old=path.read_bytes();mode=path.stat().st_mode&0o777;gid=path.stat().st_gid
        value='http://127.0.0.1:'+str(trial)+'/search'
        lines=[line for line in old.decode().splitlines() if not line.startswith('NUVORA_SEARCH_ENDPOINT=')]
        try:
            atomic(path,('\n'.join(lines)+'\nNUVORA_SEARCH_ENDPOINT='+value+'\n').encode(),mode,gid)
            run('systemctl','restart','nuvora');wait(8000,path='/healthz')
        except BaseException:
            atomic(path,old,mode,gid);run('systemctl','restart','nuvora');raise
        atomic(root/'manifest.json',json.dumps({'project':project,'port':trial,'provider':'SearXNG'}).encode())
        atomic(pointer,json.dumps({'project':project,'compose':str(root/'compose.yml')}).encode())
        if previous and previous.get('project','').startswith('nuvora-search-'):
            subprocess.run(['docker','compose','-p',previous['project'],'-f',previous['compose'],'down'])
        print('Nuvora Search подключён к локальному SearXNG. Покрытие зависит от доступности внешних источников.',flush=True)
    except BaseException:
        subprocess.run(['docker','compose','-p',project,'-f',str(root/'compose.yml'),'down'])
        raise


def main():
    parser=argparse.ArgumentParser();parser.add_argument('service',choices=['nuva','translator','search']);args=parser.parse_args()
    if os.geteuid()!=0 or socket.gethostname().split('.')[0]!='mtdcxvxamn':raise SystemExit('Запустите на новом VPS от root.')
    os.umask(0o077)
    {'nuva':nuva,'translator':translator,'search':search}[args.service]()
if __name__=='__main__':main()
