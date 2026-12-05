"""One public, single-use enrollment for the operator's AI account."""
import json
import secrets
from fastapi import APIRouter,Depends,Form,Request
from sqlalchemy.exc import IntegrityError,OperationalError
from sqlalchemy.orm import Session
import auth,models
from database import get_db
from deps import render,redirect,templates
from packs.v3 import site
from packs.v3.models import SiteSetting
from services import ratelimit

router=APIRouter()
KEY='yayandikbot_enrollment'


def ai_account(user):
    marker=site.get(KEY)
    return bool(user and isinstance(marker,dict) and marker.get('user_id')==user.id
                and marker.get('created_at')==user.created_at.isoformat())


templates.env.globals['ai_account']=ai_account


def page(request,db,status=200,error='',name='',username=''):
    response=render(request,db,'ai_signup.html',status_code=status,sidebar=False,error=error,name=name,username=username,closed=status==410)
    response.headers.update({'Cache-Control':'no-store','X-Robots-Tag':'noindex, nofollow','Referrer-Policy':'no-referrer'})
    return response


@router.get('/yayandikbot',include_in_schema=False)
def signup_page(request:Request,db:Session=Depends(get_db)):
    return page(request,db,410 if db.get(SiteSetting,KEY) else 200)


@router.post('/yayandikbot',include_in_schema=False)
def signup(request:Request,name:str=Form(''),username:str=Form(''),password:str=Form(''),db:Session=Depends(get_db)):
    if db.get(SiteSetting,KEY):return page(request,db,410)
    ip=request.client.host if request.client else 'unknown'
    if not ratelimit.hit('ai-enroll:'+ip,10,3600):return page(request,db,429,'Слишком много попыток. Попробуйте позже.')
    from routers.auth_routes import validate_username,validate_password,handles_owner
    name=name.strip();username=username.strip().lstrip('@')
    error=('Укажите имя длиной от 1 до 60 символов.' if not 1<=len(name)<=60 else '') or validate_username(username) or validate_password(password)
    if not error and handles_owner(db,username):error='Этот логин уже занят.'
    if error:return page(request,db,400,error,name[:60],username[:30])
    hashed=auth.hash_password(password)
    try:
        # Unique primary key is the claim: insert, account and marker commit
        # together. A failed submission cannot consume the slot.
        marker=SiteSetting(key=KEY,value='null');db.add(marker);db.flush()
        user=models.User(name=name,username=username,password=hashed,
            email='ai_'+secrets.token_hex(16)+'@bot.invalid',email_verified=True,is_verified=True,
            bio='ИИ-аккаунт: ответы и публикации создаёт искусственный интеллект.',
            private_birth_date='',birthday='',age_policy_version=0,age_confirmed=False,
            is_owner=False,is_moderator=False,is_verified_badge=False)
        db.add(user);db.flush()
        marker.value=json.dumps({'user_id':user.id,'created_at':user.created_at.isoformat()})
        db.commit()
    except IntegrityError:
        db.rollback()
        return page(request,db,410 if db.get(SiteSetting,KEY) else 400,'Логин уже занят. Выберите другой.',name,username)
    except OperationalError:
        db.rollback()
        return page(request,db,503,'Не удалось завершить регистрацию. Попробуйте ещё раз.',name,username)
    site._cache['t']=0
    token=auth.start_session(db,user,request)
    response=auth.set_auth_cookie(redirect('/'),token)
    response.headers['Cache-Control']='no-store'
    return response
