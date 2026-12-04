import os,sys,json,time,tracemalloc,tempfile,statistics
from pathlib import Path
repo=Path(sys.argv[1]).resolve();sys.path.insert(0,str(repo));os.chdir(repo)
root=Path(tempfile.mkdtemp(prefix='nv-v4-bench-'))
os.environ.update(DATABASE_URL='sqlite:///'+str(root/'bench.db'),SECRET_KEY='benchmark-only-not-production-32-byte-secret',OWNER_USERNAME='bench',VAPID_AUTO='0',SMTP_USER='',SMTP_PASSWORD='',MODERATION_ENABLED='0',SEMANTIC_REVIEW_ENABLED='0',EVENTS_X2='0')
import main,models,auth
from services import age_assurance
from database import SessionLocal,engine
from datetime import datetime,timedelta
from fastapi.testclient import TestClient
from sqlalchemy import event
now=datetime.utcnow()
with SessionLocal() as db:
 u=models.User(username='bench',name='Bench',email='bench@example.com',password=auth.hash_password('bench-password'),is_verified=True,email_verified=True,pd_consent_at=now,public_consent_at=now,age_confirmed=True,age_policy_version=age_assurance.POLICY_VERSION,private_birth_date='2000-01-15',last_seen=now)
 db.add(u);db.flush();uid=u.id
 peers=[models.User(username=f'peer{i}',name=f'Peer {i}',email=f'peer{i}@example.com',password='not-used',is_verified=True,email_verified=True) for i in range(35)]
 db.add_all(peers);db.flush()
 posts=[models.Post(user_id=peers[i%35].id,content=f'Post {i} #topic{i%5}',created_at=now-timedelta(minutes=i),views=i*3) for i in range(80)]
 db.add_all(posts);db.flush()
 db.execute(models.Comment.__table__.insert(),[dict(user_id=peers[j%35].id,post_id=p.id,content='Benchmark comment') for p in posts for j in range(30)])
 db.execute(models.Like.__table__.insert(),[dict(user_id=peers[j%35].id,post_id=p.id) for p in posts for j in range(20)])
 db.add_all([models.Message(sender_id=p.id,receiver_id=uid,content='Hello',is_read=True) for p in peers])
 groups=[models.GroupChat(name=f'Group {i}',owner_id=uid) for i in range(12)];db.add_all(groups);db.flush()
 db.add_all([models.GroupMember(group_id=g.id,user_id=uid,is_admin=True) for g in groups])
 db.add_all([models.GroupMessage(group_id=g.id,sender_id=uid,content=f'message {j}') for g in groups for j in range(5)])
 db.add_all([models.Notification(user_id=uid,from_user_id=peers[i%35].id,post_id=posts[i].id,type='comment',text=f'Event {i}',is_read=True) for i in range(40)])
 db.commit()
c=TestClient(main.app,base_url='http://testserver',headers={'Origin':'http://testserver'})
r=c.post('/login',data={'username':'bench','password':'bench-password'},follow_redirects=False);assert r.status_code==303
results={}
for url in ['/messages','/notifications','/?tab=foryou']:
 assert c.get(url).status_code==200
 samples=[]
 for repeat in range(3):
  queries=[]
  def count(*args):queries.append(args[2])
  event.listen(engine,'before_cursor_execute',count)
  tracemalloc.start();started=time.perf_counter()
  r=c.get(url)
  elapsed=(time.perf_counter()-started)*1000;_,peak=tracemalloc.get_traced_memory();tracemalloc.stop()
  event.remove(engine,'before_cursor_execute',count)
  assert r.status_code==200
  samples.append({'ms':round(elapsed,2),'queries':len(queries),'peak_kib':round(peak/1024,1)})
 results[url]={k:statistics.median(s[k] for s in samples) for k in samples[0]}
print(json.dumps({'fixtures':{'posts':80,'comments':2400,'likes':1600,'peers':35,'groups':12,'notifications':40},'results':results}))
