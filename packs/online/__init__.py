"""Four private multiplayer games with optimistic concurrency and no public matchmaking."""
from datetime import datetime
import json,secrets
from fastapi import APIRouter,Depends,HTTPException,Request,Form
from fastapi.responses import JSONResponse
from sqlalchemy import Column,String,Integer,Text,DateTime,ForeignKey,or_,and_,event,delete
from sqlalchemy.orm import Session
from database import Base,get_db
from deps import current_user,render,redirect
from services import ratelimit
import models
from . import engine
router=APIRouter()
MENU=[('/play','dice','Онлайн-игры','Разделы')]
CSS=['packs/online/games.css'];JS=['packs/online/games.js']
class Room(Base):
    __tablename__='online_rooms'
    id=Column(String(48),primary_key=True)
    host=Column(Integer,ForeignKey('users.id',ondelete='CASCADE'),index=True,nullable=False)
    host_identity=Column(String(40),nullable=False)
    guest=Column(Integer,ForeignKey('users.id',ondelete='CASCADE'),index=True)
    guest_identity=Column(String(40))
    state=Column(Text,nullable=False)
    version=Column(Integer,nullable=False,default=0)
    created_at=Column(DateTime,default=datetime.utcnow,nullable=False)

def actor(request,db):
    user=current_user(request,db)
    if not user:raise HTTPException(401)
    return user

def room(db,id):
    value=db.get(Room,id)
    if not value:raise HTTPException(404)
    return value

def role(value,user):
    ident=user.created_at.isoformat()
    return 1 if value.host==user.id and value.host_identity==ident else 2 if value.guest==user.id and value.guest_identity==ident else 0

def data(value,user):
    return {'state':json.loads(value.state),'version':value.version,'role':role(value,user),'ready':value.guest is not None}

@router.get('/play')
def games(request:Request,db:Session=Depends(get_db)):
    if not current_user(request,db):return redirect('/login?next=/play')
    return render(request,db,'online/lobby.html',kinds=engine.KINDS)

@router.post('/play/create')
def create(request:Request,kind:str=Form(...),db:Session=Depends(get_db)):
    user=actor(request,db)
    if kind not in engine.KINDS:raise HTTPException(400)
    if not ratelimit.hit(f'new-game:{user.id}',10,3600):raise HTTPException(429)
    value=Room(id=secrets.token_urlsafe(24),host=user.id,host_identity=user.created_at.isoformat(),state=json.dumps(engine.initial(kind)))
    db.add(value);db.commit();return redirect('/play/'+value.id)

@router.get('/play/{id}')
def page(id:str,request:Request,db:Session=Depends(get_db)):
    user=actor(request,db);value=room(db,id)
    return render(request,db,'online/room.html',room_id=id,joined=bool(role(value,user)),full=value.guest is not None,game_name=engine.KINDS[json.loads(value.state)['kind']])

@router.post('/play/{id}/join')
def join(id:str,request:Request,db:Session=Depends(get_db)):
    user=actor(request,db);value=room(db,id)
    if role(value,user):return redirect('/play/'+id)
    blocked=db.query(models.UserBlock.id).filter(or_(and_(models.UserBlock.blocker_id==value.host,models.UserBlock.blocked_id==user.id),and_(models.UserBlock.blocked_id==value.host,models.UserBlock.blocker_id==user.id))).first()
    if blocked:raise HTTPException(403)
    if not db.query(Room).filter_by(id=id,guest=None).update({'guest':user.id,'guest_identity':user.created_at.isoformat(),'version':Room.version+1},synchronize_session=False):raise HTTPException(409,'Место уже занято')
    db.commit();return redirect('/play/'+id)

@router.get('/play/{id}/state')
def snapshot(id:str,request:Request,db:Session=Depends(get_db)):
    user=actor(request,db);value=room(db,id)
    if not role(value,user):raise HTTPException(403)
    return JSONResponse(data(value,user),headers={'Cache-Control':'no-store'})

@router.post('/play/{id}/move')
def play(id:str,payload:dict,request:Request,db:Session=Depends(get_db)):
    user=actor(request,db);value=room(db,id);p=role(value,user);state=json.loads(value.state)
    if not p or not value.guest or state['turn']!=p:raise HTTPException(403,'Сейчас ход другого игрока')
    if type(payload.get('version')) is not int or payload['version']!=value.version:raise HTTPException(409,'Обновите поле')
    try:updated=engine.move(state,payload.get('index'),payload.get('amount',1))
    except ValueError as error:raise HTTPException(400,str(error))
    if not db.query(Room).filter_by(id=id,version=value.version).update({'state':json.dumps(updated),'version':Room.version+1},synchronize_session=False):db.rollback();raise HTTPException(409)
    db.commit();db.refresh(value);return data(value,user)

@event.listens_for(models.User,'before_delete')
def purge(mapper,connection,user):
    connection.execute(delete(Room).where(or_(Room.host==user.id,Room.guest==user.id)))
