import json,os,re,threading,uuid,hmac,hashlib
import config
from pathlib import Path
from datetime import datetime,timedelta
from fastapi import APIRouter,Depends,Request
from fastapi.responses import FileResponse,JSONResponse
from sqlalchemy.orm import Session
from database import get_db
from deps import current_user,render,redirect
from services import ratelimit
from . import documents,providers,python_runner
from .models import Artifact

router=APIRouter();_python_slots=threading.BoundedSemaphore(1)
MIMES={'docx':'application/vnd.openxmlformats-officedocument.wordprocessingml.document','pptx':'application/vnd.openxmlformats-officedocument.presentationml.presentation','py':'text/x-python'}


def root():return Path(os.environ.get('NUVA_ARTIFACT_DIR','data/nuva_artifacts')).resolve()


def _artifact_token(user,nonce=None):
    nonce=nonce or uuid.uuid4().hex[:16]
    identity=f'{user.id}:{user.created_at}:{nonce}'.encode()
    tag=hmac.new(config.SECRET_KEY.encode(),identity,hashlib.sha256).hexdigest()[:16]
    return nonce+tag


def error(message,status=400):return JSONResponse({'ok':False,'error':message},status_code=status)


def allowed(request,db):
    user=current_user(request,db)
    if not user:return None,error('Войдите в аккаунт.',401)
    if user.is_blocked:return None,error('Действие недоступно.',403)
    if not user.is_owner and not ratelimit.hit(f'nuva-tool:{user.id}',10,3600):return None,error('Лимит инструментов на час исчерпан.',429)
    return user,None


@router.get('/ai/workshop')
def workshop(request:Request,db:Session=Depends(get_db)):
    if not current_user(request,db):return redirect('/login?next=/ai/workshop')
    return render(request,db,'nuva_tools/workshop.html',caps=providers.capabilities())


@router.post('/ai/workshop/draft')
def draft(request:Request,payload:dict,db:Session=Depends(get_db)):
    user,denied=allowed(request,db)
    if denied is not None:return denied
    from packs.v3 import nuva_model
    topic=str(payload.get('topic','')).strip()[:1500];kind=payload.get('kind')
    if not topic or not isinstance(kind,str) or kind not in MIMES:return error('Укажите задание и формат.')
    if not nuva_model.enabled():return error('Модель Нувы не подключена. Текст или код можно ввести самостоятельно.',503)
    prompt=('Напиши только Python-код без Markdown, с комментариями на русском. Стандартная библиотека, без сети и установки пакетов. Задача: ' if kind=='py' else
            'Подготовь грамотный русский черновик. Заголовки начинай с #, разделы отделяй пустой строкой. Не утверждай, что файл уже создан. Задание: ')+topic
    answer=nuva_model.chat(prompt,[],user,[])
    if not answer:return error('Модель не ответила. Введите текст самостоятельно или повторите позже.',503)
    if kind=='py' and answer.startswith('```'):answer=re.sub(r'^```(?:python)?\s*|\s*```$','',answer)
    return JSONResponse({'ok':True,'text':answer,'draft':True})


@router.post('/ai/workshop/document')
def document(request:Request,payload:dict,db:Session=Depends(get_db)):
    user,denied=allowed(request,db)
    if denied is not None:return denied
    kind=payload.get('kind');title=str(payload.get('title','')).strip();content=str(payload.get('content',''))
    try:data=documents.render(kind,title,content)
    except ImportError:return error('Библиотеки создания документов ещё не установлены.',503)
    except ValueError as exc:return error(str(exc))
    if len(data)>8*1024*1024:return error('Файл слишком большой.')
    folder=root();folder.mkdir(parents=True,exist_ok=True,mode=0o700)
    token=_artifact_token(user);path=folder/(token+'.'+kind)
    with path.open('xb') as f:os.chmod(path,0o600);f.write(data)
    try:
        db.add(Artifact(id=token,user_id=user.id,kind=kind,title=title,expires_at=datetime.utcnow()+timedelta(days=1)));db.commit()
    except Exception:
        path.unlink(missing_ok=True);raise
    return JSONResponse({'ok':True,'url':'/ai/workshop/files/'+token,'expires_hours':24,'bytes':len(data)})


@router.get('/ai/workshop/files/{token}')
def download(token:str,request:Request,db:Session=Depends(get_db)):
    user=current_user(request,db)
    if not user:return error('Войдите в аккаунт.',401)
    item=db.get(Artifact,token) if re.fullmatch('[a-f0-9]{32}',token) else None
    if not item or item.user_id!=user.id or not hmac.compare_digest(token,_artifact_token(user,token[:16])):return error('Файл не найден.',404)
    if item.expires_at<=datetime.utcnow():return error('Срок хранения файла закончился.',410)
    path=root()/(item.id+'.'+item.kind)
    if not path.is_file() or path.is_symlink():return error('Файл не найден.',404)
    filename=re.sub(r'[\x00-\x1f/\\:*?"<>|]','',item.title).strip('. ')[:80] or 'Nuva'
    return FileResponse(path,media_type=MIMES[item.kind],filename=filename+'.'+item.kind,headers={'Cache-Control':'private, no-store','X-Content-Type-Options':'nosniff'})


@router.post('/ai/workshop/python')
def python(request:Request,payload:dict,db:Session=Depends(get_db)):
    user,denied=allowed(request,db)
    if denied is not None:return denied
    if not _python_slots.acquire(blocking=False):return error('Python занят. Повторите позже.',429)
    try:
        try:return JSONResponse(python_runner.run(payload.get('code')))
        except ValueError as exc:return error(str(exc))
        except RuntimeError as exc:return error(str(exc),503)
    finally:_python_slots.release()


@router.post('/ai/workshop/research')
def research(request:Request,payload:dict,db:Session=Depends(get_db)):
    user,denied=allowed(request,db)
    if denied is not None:return denied
    question=str(payload.get('question','')).strip()
    if not question:return error('Напишите вопрос для поиска.')
    try:sources=providers.search(question)
    except RuntimeError as exc:return error(str(exc),503)
    except Exception:return error('Поисковый сервис не ответил.',502)
    return JSONResponse({'ok':True,'sources':sources,'scope':'Поисковая выдача с фрагментами. Полные страницы не прочитаны.'})


@router.post('/ai/workshop/vision')
async def vision(request:Request,db:Session=Depends(get_db)):
    user,denied=allowed(request,db)
    if denied is not None:return denied
    if not providers.capabilities()['vision']:return error('Модель для фотографий ещё не подключена.',503)
    form=await request.form();file=form.get('photo')
    if not hasattr(file,'read'):return error('Выберите фотографию.')
    data=await file.read(8*1024*1024+1)
    from starlette.concurrency import run_in_threadpool
    try:answer=await run_in_threadpool(providers.vision,data,str(form.get('question','')))
    except RuntimeError as exc:return error(str(exc),503)
    except Exception:return error('Не удалось обработать изображение. Проверьте файл и подключение модели.',502)
    return JSONResponse({'ok':True,'text':answer})


def cleanup(db):
    for item in db.query(Artifact).filter(Artifact.expires_at<datetime.utcnow()).limit(100):
        if re.fullmatch('[a-f0-9]{32}',item.id) and item.kind in MIMES:(root()/(item.id+'.'+item.kind)).unlink(missing_ok=True)
        db.delete(item)
    db.commit()
