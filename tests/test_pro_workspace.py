import io
import json
from zipfile import ZipFile
from xml.etree import ElementTree

from tests.conftest import make_client, register
from database import SessionLocal
from packs.pro import WorkItem, WorkVersion, FEATURES
import models


def create(client, **values):
    data={'title':'Идея','content':'Привет, мир!','kind':'draft',**values}
    response=client.post('/pro/items',data=data,follow_redirects=False)
    assert response.status_code==303,response.text[:300]
    return int(response.headers['location'].split('/')[-1])


def test_pro_gate_and_ownership(owner, alice, anon):
    assert len(FEATURES)==15
    assert alice.post('/pro/items',data={'title':'Чужой'}).status_code==403
    item=create(owner)
    assert alice.get(f'/pro/items/{item}').status_code==403
    assert alice.get(f'/pro/items/{item}/export/md').status_code==404
    assert anon.get(f'/pro/api/items/{item}').status_code==401
    assert owner.get('/pro/workspace').status_code==200
    assert 'Nuvora Pro' in owner.get('/plus').text


def test_versions_conflicts_restore_and_export(owner):
    item=create(owner,content='Первый текст')
    first=owner.get(f'/pro/api/items/{item}').json()
    r=owner.post(f'/pro/items/{item}/save',data={**first,'content':'Второй текст'},follow_redirects=False)
    assert r.status_code==303
    assert owner.post(f'/pro/items/{item}/save',data={**first,'content':'Затёртый текст'}).status_code==409
    assert owner.get(f'/pro/api/items/{item}').json()['content']=='Второй текст'
    with SessionLocal() as db:version=db.query(WorkVersion).filter_by(item_id=item).order_by(WorkVersion.id).first().id
    assert owner.post(f'/pro/items/{item}/restore/{version}',follow_redirects=False).status_code==303
    assert owner.get(f'/pro/api/items/{item}').json()['content']=='Первый текст'
    response=owner.get(f'/pro/items/{item}/export/docx')
    assert response.status_code==200
    with ZipFile(io.BytesIO(response.content)) as archive:
        root=ElementTree.fromstring(archive.read('word/document.xml'))
        assert 'Первый текст' in ''.join(root.itertext())
    assert 'Первый текст' in owner.get(f'/pro/items/{item}/export/md').text


def test_import_validates_before_writes_and_ignores_owner_ids(owner, alice):
    item=create(owner,kind='template',planned='2026-12-20',notes='Личный источник')
    backup=owner.get('/pro/backup').json()
    backup['items'][0]['user_id']=999
    response=owner.post('/pro/import',files={'file':('backup.json',json.dumps(backup).encode(),'application/json')},follow_redirects=False)
    assert response.status_code==303
    assert len(owner.get('/pro/backup').json()['items'])==2
    broken={'format':'nuvora-pro-1','items':[{'title':'Хорошо'},{'kind':'bad'}]}
    assert owner.post('/pro/import',files={'file':('backup.json',json.dumps(broken).encode())}).status_code==400
    assert len(owner.get('/pro/backup').json()['items'])==2
    assert alice.get('/pro/backup').json()['items']==[]
    assert '2026-12-20' in owner.get('/pro/workspace?view=calendar').text
    assert owner.get(f'/pro/items/{item}').status_code==200


def test_template_copy_reading_validation_and_xss(owner):
    item=create(owner,kind='template',title='<script>bad()</script>',content='Структура')
    assert '&lt;script&gt;' in owner.get('/pro/workspace').text
    response=owner.post(f'/pro/items/{item}/copy',follow_redirects=False)
    duplicate=int(response.headers['location'].split('/')[-1])
    assert owner.get(f'/pro/api/items/{duplicate}').json()['kind']=='draft'
    assert owner.post('/pro/items',data={'kind':'reading','content':'javascript:alert(1)'}).status_code==400
    reading=create(owner,kind='reading',content='https://example.com')
    assert 'noopener noreferrer' in owner.get(f'/pro/items/{reading}').text


def test_expired_subscriber_can_export_and_delete(alice):
    with SessionLocal() as db:
        user=db.query(models.User).filter_by(username='alice').one();user.is_owner=True;db.commit()
    item=create(alice)
    with SessionLocal() as db:
        user=db.query(models.User).filter_by(username='alice').one();user.is_owner=False;db.commit()
    assert alice.get(f'/pro/items/{item}/export/md').status_code==200
    assert alice.post(f'/pro/items/{item}/delete',follow_redirects=False).status_code==303
    with SessionLocal() as db:assert db.query(WorkVersion).filter_by(item_id=item).count()==0


def test_glass_saved_per_account_without_changing_other_prefs(alice,bob):
    r=alice.post('/design/glass',data={'intensity':'37'},follow_redirects=False)
    assert r.status_code==303
    assert 'value="37"' in alice.get('/settings?section=appearance').text
    assert 'value="25"' in bob.get('/settings?section=appearance').text
    assert alice.post('/design/glass',data={'intensity':'101'}).status_code==400
    assert alice.post('/design/glass',data={'intensity':'0'},follow_redirects=False).status_code==303
    assert '"_glass_intensity": 0' in alice.get('/').text


def test_paid_accounts_are_isolated_and_user_deletion_cleans_workspace(owner,alice):
    from datetime import datetime,timedelta
    with SessionLocal() as db:
        u=db.query(models.User).filter_by(username='alice').one();u.is_plus=True;u.plus_until=datetime.utcnow()+timedelta(days=5);db.commit()
    item=create(owner)
    assert alice.get(f'/pro/api/items/{item}').status_code==404
    assert alice.post(f'/pro/items/{item}/restore/1').status_code==404
    assert alice.post(f'/pro/items/{item}/save',data={'version':'1','title':'Hacked'}).status_code==404
    owned=create(alice)
    with SessionLocal() as db:
        user=db.query(models.User).filter_by(username='alice').one()
        from routers.settings import purge_user
        purge_user(db,user)
        assert db.query(WorkItem).filter_by(id=owned).count()==0
        assert db.query(WorkVersion).filter_by(item_id=owned).count()==0


def test_import_limit_url_validation_and_version_retention(owner):
    assert owner.post('/pro/items',data={'kind':'reading','content':'https://[bad'}).status_code==400
    assert owner.post('/pro/items',data={'title':'date','planned':'2026-99-30'}).status_code==400
    item=create(owner)
    for i in range(32):
        data=owner.get(f'/pro/api/items/{item}').json()
        assert owner.post(f'/pro/items/{item}/save',data={**data,'content':f'Текст {i}'},follow_redirects=False).status_code==303
    with SessionLocal() as db:assert db.query(WorkVersion).filter_by(item_id=item).count()==30
