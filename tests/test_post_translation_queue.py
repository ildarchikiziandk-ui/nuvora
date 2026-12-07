from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
import threading

import pytest
from sqlalchemy import text as sql_text

import models
from database import SessionLocal
from services import post_translation as stored, content_translation as content, translation_provider as provider
from tests.test_translation import post, request, configured, mock_provider, J


@pytest.fixture
def local(monkeypatch):
    configured(monkeypatch)
    original = provider.settings()
    monkeypatch.setattr(provider, 'settings', lambda: {**original, 'provider':'local', 'local_token':'test'})
    return mock_provider(monkeypatch, '**Hello**')


def drain():
    for _ in range(20):
        if not stored.run_one():
            return
    pytest.fail('Queue did not drain')


def test_publication_queues_without_inference_and_many_readers_reuse_forever(alice, bob, local):
    pid = post(alice, '**Привет, мир!**')
    assert local == []
    with SessionLocal() as db:
        assert db.query(stored.PostTranslation).count() == 2
    pending = request(alice, 'post', pid, target='en', external_consent=False)
    assert pending.status_code == 202 and pending.json()['pending']
    assert local == []
    drain()
    assert len(local) == 1
    with SessionLocal() as db:
        rows = db.query(stored.PostTranslation).all()
        for row in rows:
            row.created_at = datetime.utcnow() - timedelta(days=400)
        content.purge_cache(db)
        db.commit()
        raw = db.execute(sql_text("SELECT translation FROM post_translations WHERE status='ready'")).scalar()
        assert raw != '**Hello**'
    for _ in range(25):
        for reader in (alice, bob):
            result = request(reader, 'post', pid, target='en', external_consent=False)
            assert result.status_code == 200
            assert result.json()['cached'] and result.json()['translation_html'] == '<b>Hello</b>'
    assert len(local) == 1


def test_edit_replaces_old_translation_but_views_do_not(alice, local):
    pid = post(alice)
    drain()
    for _ in range(3):
        alice.get(f'/post/{pid}')
    drain()
    assert len(local) == 1
    response = alice.post(f'/post/{pid}/edit', json={'content':'Теперь совершенно другой текст'}, headers=J)
    assert response.status_code == 200
    assert request(alice,'post',pid,target='en',external_consent=False).status_code == 202
    drain()
    assert len(local) == 2
    with SessionLocal() as db:
        assert db.query(stored.PostTranslation).count() == 2
        assert all(row.content_hash == stored.digest('Теперь совершенно другой текст') for row in db.query(stored.PostTranslation))


def test_draft_and_scheduled_publication(alice, local):
    with SessionLocal() as db:
        user = db.query(models.User).filter_by(username='alice').one()
        draft = models.Post(user_id=user.id,content='Новый черновик',is_draft=True,is_published=True)
        scheduled = models.Post(user_id=user.id,content='Отложенная публикация',is_published=True,scheduled_at=datetime.utcnow()+timedelta(days=1))
        db.add_all([draft,scheduled]);db.commit()
        draft_id, scheduled_id = draft.id,scheduled.id
        assert db.query(stored.PostTranslation).filter_by(post_id=draft_id).count() == 0
        assert db.query(stored.PostTranslation).filter_by(post_id=scheduled_id).count() == 2
    assert not stored.run_one()
    with SessionLocal() as db:
        db.get(models.Post,draft_id).is_draft=False
        db.get(models.Post,scheduled_id).scheduled_at=None
        db.commit()
    drain()
    assert len(local) == 2


def test_failure_is_delayed_and_reads_do_not_restart_model(alice, local, monkeypatch):
    attempts=[]
    async def fail(*args):
        attempts.append(1)
        raise provider.TranslationError('unavailable')
    monkeypatch.setattr(provider,'translate_one',fail)
    pid=post(alice)
    drain()
    assert len(attempts)==1
    for _ in range(5):
        assert request(alice,'post',pid,target='en',external_consent=False).json()['pending']
    assert not stored.run_one() and len(attempts)==1
    async def success(*args):return 'Hello'
    monkeypatch.setattr(provider,'translate_one',success)
    with SessionLocal() as db:
        row=db.query(stored.PostTranslation).filter_by(target='en').one()
        row.available_at=datetime.utcnow()-timedelta(seconds=1);db.commit()
    drain()
    assert request(alice,'post',pid,target='en',external_consent=False).json()['translation']=='Hello'


def test_concurrent_workers_cannot_start_second_inference(alice, local, monkeypatch):
    post(alice)
    assert stored.run_one()  # same-language RU job does not invoke the model
    entered,release=threading.Event(),threading.Event()
    calls=[]
    async def delayed(*args):
        calls.append(1);entered.set();assert release.wait(5);return 'Hello'
    monkeypatch.setattr(provider,'translate_one',delayed)
    with ThreadPoolExecutor(max_workers=2) as pool:
        first=pool.submit(stored.run_one)
        assert entered.wait(5)
        assert pool.submit(stored.run_one).result(timeout=3) is False
        release.set()
        assert first.result(timeout=5)
    assert len(calls)==1


def test_deleted_post_during_inference_does_not_leave_private_translation(alice, local, monkeypatch):
    pid=post(alice)
    async def delete_while_translating(*args):
        with SessionLocal() as db:
            db.delete(db.get(models.Post,pid));db.commit()
        return 'Must not be stored'
    monkeypatch.setattr(provider,'translate_one',delete_while_translating)
    drain()
    with SessionLocal() as db:
        assert db.query(stored.PostTranslation).count()==0
    assert request(alice,'post',pid,target='en',external_consent=False).status_code==404


def test_private_translation_never_grants_post_access(alice, bob, local):
    pid=post(alice)
    with SessionLocal() as db:
        db.get(models.Post,pid).visibility='followers';db.commit()
    drain()
    assert request(bob,'post',pid,target='en',external_consent=False).status_code==404
    assert request(alice,'post',pid,target='en',external_consent=False).json()['cached']


def test_reversed_language_and_external_provider_guard(alice, local, monkeypatch):
    post(alice,'Hello, how are you today?')
    drain()
    assert local==[('Hello, how are you today?', 'ru')]
    monkeypatch.setattr(provider,'is_local',lambda:False)
    post(alice,'Новый русский пост')
    assert not stored.run_one()
    assert len(local)==1


def test_rollback_does_not_publish_queue_rows(alice, local):
    with SessionLocal() as db:
        user=db.query(models.User).filter_by(username='alice').one()
        db.add(models.Post(user_id=user.id,content='Откат транзакции'))
        db.flush()
        assert db.query(stored.PostTranslation).count()==2
        db.rollback()
    with SessionLocal() as db:
        assert db.query(stored.PostTranslation).count()==0


def test_edit_during_inference_discards_old_result(alice, local, monkeypatch):
    pid=post(alice)
    async def edit_while_translating(*args):
        with SessionLocal() as db:
            db.get(models.Post,pid).content='Совсем новый текст после редактирования'
            db.commit()
        return 'Old result'
    monkeypatch.setattr(provider,'translate_one',edit_while_translating)
    assert stored.run_one()
    assert stored.run_one()
    with SessionLocal() as db:
        assert not db.query(stored.PostTranslation).filter_by(status='ready').count()
        assert all(row.content_hash==stored.digest('Совсем новый текст после редактирования') for row in db.query(stored.PostTranslation))


def test_legacy_cached_translation_is_promoted_without_model(alice, local):
    pid=post(alice)
    with SessionLocal() as db:
        key=content.revision('post',pid,'Привет, мир!','en')
        content.cache_put(db,key,'Already translated')
    result=request(alice,'post',pid,target='en',external_consent=False)
    assert result.json()['translation']=='Already translated'
    drain()
    assert local==[]
    with SessionLocal() as db:
        db.query(models.ContentTranslationCache).delete();db.commit()
    assert request(alice,'post',pid,target='en',external_consent=False).json()['translation']=='Already translated'


def test_quote_post_comment_is_translated_on_publication(alice, local):
    original_id=post(alice,'Hello, original post')
    drain();local.clear()
    with SessionLocal() as db:
        user=db.query(models.User).filter_by(username='alice').one()
        quote=models.Post(user_id=user.id,is_repost=True,repost_id=original_id,content='',original_comment='Мой комментарий к репосту')
        db.add(quote);db.commit();quote_id=quote.id
    drain()
    assert local==[('Мой комментарий к репосту','en')]
    result=request(alice,'post',quote_id,target='en',external_consent=False)
    assert result.json()['translation']=='**Hello**'


def test_normal_and_bulk_post_deletion_remove_only_their_translations(alice, local):
    first,second=post(alice),post(alice,'Вторая публикация')
    drain()
    assert alice.post(f'/post/{first}/delete',headers=J).json()['ok']
    with SessionLocal() as db:
        assert db.query(stored.PostTranslation).filter_by(post_id=first).count()==0
        assert db.query(stored.PostTranslation).filter_by(post_id=second).count()==2
        db.query(models.Post).filter_by(id=second).delete(synchronize_session=False)
        db.commit()
        assert db.query(stored.PostTranslation).count()==0


def test_additive_migration_keeps_existing_posts(alice, local):
    import migrations
    from database import engine
    pid=post(alice,'Пост из предыдущей версии')
    stored.PostTranslation.__table__.drop(engine)
    migrations.run()
    with SessionLocal() as db:
        assert db.get(models.Post,pid).content=='Пост из предыдущей версии'
        assert db.query(stored.PostTranslation).count()==0
    assert request(alice,'post',pid,target='en',external_consent=False).status_code==202
    drain()
    assert len(local)==1
