"""Synthetic localhost fixture, never opens the production database."""
import os,sys,tempfile
from pathlib import Path
repo=Path(__file__).resolve().parents[1];sys.path.insert(0,str(repo));os.chdir(repo)
root=Path(tempfile.mkdtemp(prefix='nv-experience-preview-'))
os.environ.update(DATABASE_URL='sqlite:///'+str(root/'preview.db'),UPLOAD_DIR=str(root/'uploads'),SECRET_KEY='preview-only-secret-at-least-thirty-two-characters',OWNER_USERNAME='preview',VAPID_AUTO='0',SMTP_USER='',SMTP_PASSWORD='',LOCAL_AI_URL='',SEMANTIC_REVIEW_ENABLED='0',EVENTS_X2='0')
import main,models,auth
from services import age_assurance
from database import SessionLocal
from datetime import datetime
from packs.v4.perspectives import Question,Answer
with SessionLocal() as db:
    users=[]
    for name in ['preview','friend']:
        u=models.User(is_owner=(name=='preview'),username=name,name='Ильдар' if name=='preview' else 'Друг',email=name+'@example.com',password=auth.hash_password('preview-password'),is_verified=True,email_verified=True,pd_consent_at=datetime.utcnow(),public_consent_at=datetime.utcnow(),age_confirmed=True,age_policy_version=age_assurance.POLICY_VERSION,private_birth_date='2000-01-15',last_seen=datetime.utcnow())
        db.add(u);db.flush();users.append(u)
    q=Question(user_id=users[0].id,title='Что вы хотели бы изменить в своём городе?',context='Какая небольшая перемена сделает обычный день заметно лучше?')
    db.add(q);db.flush()
    db.add(Answer(question_id=q.id,user_id=users[1].id,text='Я бы сделал больше тихих зелёных мест, где можно встретиться и поговорить.'))
    for i in range(25):db.add(models.Post(user_id=users[1].id,content=f'Сегодняшняя мысль {i}: иногда стоит посмотреть на привычное с другого ракурса. #день'))
    db.commit()
import uvicorn
uvicorn.run(main.app,host='127.0.0.1',port=int(os.environ.get('NV_PREVIEW_PORT','8077')),log_level='warning')
