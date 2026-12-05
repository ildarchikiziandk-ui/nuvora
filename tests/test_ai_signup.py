import json
from database import SessionLocal
from packs.v3.models import SiteSetting
from routers.ai_signup import KEY
import auth,models


def data(**kw):
    return dict(name='Яндик | Nuvora',username='yandik_ai',password='synthetic-pass123',**kw)


def test_single_use_ai_enrollment_without_human_fields(anon):
    page=anon.get('/yayandikbot')
    assert page.status_code==200 and page.headers['cache-control']=='no-store'
    assert 'name="email"' not in page.text and 'name="birth_date"' not in page.text
    r=anon.post('/yayandikbot',data=data(),follow_redirects=False)
    assert r.status_code==303
    with SessionLocal() as db:
        u=db.query(models.User).filter_by(username='yandik_ai').one()
        uid=u.id
        assert auth.verify_password('synthetic-pass123',u.password)
        assert not u.private_birth_date and not u.birthday and not u.is_owner and not u.is_moderator
        assert not u.pd_consent_at and not u.age_confirmed
        assert json.loads(db.get(SiteSetting,KEY).value)['user_id']==uid
    assert 'aria-label="ИИ"' in anon.get('/profile/yandik_ai').text
    assert anon.get('/').status_code==200
    assert anon.post('/post/create',data={'content':'Я ИИ-помощник'},headers={'X-Requested-With':'fetch'}).status_code==200
    assert anon.get('/yayandikbot').status_code==410
    assert anon.post('/yayandikbot',data={'name':'Other','username':'other_ai','password':'another-pass123'}).status_code==410
    with SessionLocal() as db:assert db.query(models.User).count()==1


def test_invalid_attempt_does_not_consume_slot(anon):
    assert anon.post('/yayandikbot',data={'name':'','username':'bad','password':'x'}).status_code==400
    with SessionLocal() as db:assert db.get(SiteSetting,KEY) is None
    assert anon.post('/yayandikbot',data=data(),follow_redirects=False).status_code==303


def test_existing_username_does_not_consume_slot(alice,anon):
    assert anon.post('/yayandikbot',data={'name':'AI','username':'Alice','password':'another-pass123'}).status_code==400
    with SessionLocal() as db:assert db.get(SiteSetting,KEY) is None


def test_deletion_does_not_reopen_slot(anon):
    anon.post('/yayandikbot',data=data())
    with SessionLocal() as db:
        u=db.query(models.User).filter_by(username='yandik_ai').one();db.delete(u);db.commit()
    assert anon.get('/yayandikbot').status_code==410


def test_ai_label_survives_name_change_but_is_not_inherited(anon):
    anon.post('/yayandikbot',data=data())
    anon.post('/settings/profile',data={'name':'Другое имя','bio':''})
    assert 'aria-label="ИИ"' in anon.get('/profile/yandik_ai').text
    with SessionLocal() as db:
        u=db.query(models.User).filter_by(username='yandik_ai').one();uid=u.id
        db.delete(u);db.commit()
        db.add(models.User(id=uid,username='human',name='Human',email='human@example.com',password='not-used'));db.commit()
    assert 'aria-label="ИИ"' not in anon.get('/profile/human').text


def test_parallel_submissions_cannot_create_two_accounts(anon):
    from concurrent.futures import ThreadPoolExecutor
    from tests.conftest import make_client
    def attempt(n):
        c=make_client()
        return c.post('/yayandikbot',data={'name':'AI','username':f'ai_user_{n}','password':'synthetic-pass123'},follow_redirects=False).status_code
    with ThreadPoolExecutor(max_workers=2) as pool:statuses=list(pool.map(attempt,(1,2)))
    assert statuses.count(303)==1 and set(statuses)<={303,410,503}
    with SessionLocal() as db:assert db.query(models.User).count()==1
