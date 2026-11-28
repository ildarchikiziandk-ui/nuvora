import json
from datetime import date, datetime, timedelta

import httpx
import pytest
from sqlalchemy import text

import config
import models
from database import SessionLocal
from services import age_evidence as A, age_assurance, moderation as M, semantic_review as S
from services.moderation_context import digest
from tests.conftest import make_client, register

J = {'X-Requested-With': 'fetch'}


@pytest.mark.parametrize('value,expected', [
    ('Сегодня мне исполнилось двенадцать лет!', 12),
    ('Мне тринадцать лет. Сегодня ходил гулять.', 13),
    ('Праздную свое 12-летие!', 12),
    ('Я родилась в 2014 году.', 11),
    ('I am 12 years old. I enjoy swimming.', 12),
    ('Мне двадцать один год.', 21),
    ('Он написал: «Мне 12 лет».', None),
    ('Если мне 12 лет, что делать?', None),
    ('Когда мне было 12 лет, я любил плавать.', None),
    ('Мне 12 лет опыта в программировании.', None),
    ('Отмечаю 12 побед подряд!', None),
    ('Мне 12 лет? Нет!', None),
    ('Мой персонаж: мне 12 лет.', None),
    ('> Мне 12 лет', None),
    ('Мне 12 лет, шучу!', None),
    ('Люблю Roblox, мемы и капибар.', None),
])
def test_age_context(value, expected):
    result = A.extract(value, date(2026, 11, 28))
    assert (min(e['lower'] for e in result) if result else None) == expected


def test_aggregation_deduplication_conflict_and_aging():
    day = date(2026, 11, 28)
    evidence = A.extract('Мне 12 лет', day)
    one = A.aggregate(evidence, 14, day)
    duplicate = A.aggregate(evidence * 10, 14, day)
    assert one == duplicate
    corroboration = A.extract('Я родился в 2014 году', day - timedelta(days=1))
    combined = A.aggregate(evidence + corroboration, 14, day)
    assert combined['priority'] > one['priority']
    assert combined['independent_days'] == 2
    contradiction = A.extract('Мне 21 год', day)
    result = A.aggregate(evidence + contradiction, 14, day)
    assert result['band'] == 'conflicting' and result['priority'] <= 30
    assert result['verified'] is False and result['calibrated'] is False
    assert A.aggregate(evidence, 14, day + timedelta(days=31))['band'] == 'unknown'
    assert A.current_range(A.extract('Мне 13 лет', day)[0], date(2027, 11, 28)) == (14, 14)


@pytest.mark.parametrize('value,category', [
    ('Я убью тебя', 'threat'),
    ('Пришли мне код из смс', 'scam'),
    ('Переведи деньги, гарантированный доход без риска', 'scam'),
    ('Новый адрес https://bank.example@evil.example/login', 'suspicious_link'),
])
def test_risk_categories(value, category):
    result = M.check(value)
    assert any(f['category'] == category for f in result['findings'])
    assert result['calibrated'] is False


@pytest.mark.parametrize('value', ['Я убью этот уровень в игре', 'Не присылай никому пароль', 'Это пример: «Пришли мне код из смс»', 'Привет, хорошего дня!'])
def test_context_does_not_hold(value):
    result = M.check(value)
    assert result['score'] < config.MOD_HOLD_THRESHOLD


def post(client, content):
    result = client.post('/post/create', data={'content': content}, headers=J)
    assert result.status_code == 200, result.text
    return result.json()['post_id']


def test_edited_content_invalidates_old_decision(owner, alice, bob):
    pid = post(alice, 'Я убью тебя')
    with SessionLocal() as db:
        old = db.query(models.ModerationFlag).filter_by(kind='post', object_id=pid, status='new').one()
        old_id = old.id
    alice.post(f'/post/{pid}/edit', json={'content': 'Переведи деньги, гарантированный доход без риска'}, headers=J)
    owner.post(f'/admin/ai/{old_id}/approve')
    assert bob.get(f'/post/{pid}').status_code == 404
    with SessionLocal() as db:
        assert db.get(models.ModerationFlag, old_id).status == 'superseded'
        assert db.query(models.ModerationFlag).filter_by(kind='post', object_id=pid, status='new').count() == 1
    alice.post(f'/post/{pid}/edit', json={'content': 'Спасибо за помощь!'}, headers=J)
    assert bob.get(f'/post/{pid}').status_code == 200
    with SessionLocal() as db:
        assert db.query(models.ModerationFlag).filter_by(kind='post', object_id=pid, status='new').count() == 0


def test_identical_edit_does_not_duplicate_flag(alice):
    pid = post(alice, 'Я убью тебя')
    for _ in range(2):
        alice.post(f'/post/{pid}/edit', json={'content': 'Я убью тебя'}, headers=J)
    with SessionLocal() as db:
        assert db.query(models.ModerationFlag).filter_by(object_id=pid, kind='post').count() == 1


def test_story_moderation_and_owner_protection(alice, owner):
    alice.post('/stories/create', data={'text_overlay': 'Пришли мне код из смс'})
    with SessionLocal() as db:
        flag = db.query(models.ModerationFlag).filter_by(kind='story').one()
        fid, sid = flag.id, flag.object_id
    owner.post(f'/admin/ai/{fid}/remove')
    with SessionLocal() as db:
        assert db.get(models.Story, sid) is None
    # Смена роли автора после создания сигнала не даёт обычному модератору трогать владельца.
    carol = register(make_client(), 'carol')
    pid = post(alice, 'Я убью тебя')
    with SessionLocal() as db:
        target = db.query(models.User).filter_by(username='alice').one()
        target.is_owner = True
        db.query(models.User).filter_by(username='carol').one().is_moderator = True
        fid = db.query(models.ModerationFlag).filter_by(kind='post', object_id=pid).one().id
        db.commit()
    carol.post(f'/admin/ai/{fid}/remove')
    with SessionLocal() as db:
        assert db.get(models.Post, pid) is not None


def enable_semantic(monkeypatch):
    monkeypatch.setattr(config, 'SEMANTIC_REVIEW_ENABLED', True)
    monkeypatch.setattr(config, 'LOCAL_AI_URL', 'http://127.0.0.1:8090/v1')


def test_job_stale_and_failure_do_not_change_content(alice, monkeypatch):
    enable_semantic(monkeypatch)
    pid = post(alice, 'Хорошего дня всем нашим друзьям!')
    with SessionLocal() as db:
        job = db.query(models.SemanticReviewJob).one()
        db.get(models.Post, pid).content = 'Уже другой текст'
        db.commit()
        monkeypatch.setattr(S, 'analyse', lambda _: pytest.fail('stale content sent to model'))
        S.tick(db)
        db.refresh(job)
        assert job.status == 'stale'
    pid2 = post(alice, 'Привет, друзья, как прошёл день?')
    def timeout(_):
        raise httpx.ReadTimeout('timeout')
    monkeypatch.setattr(S, 'analyse', timeout)
    with SessionLocal() as db:
        S.tick(db)
        assert db.query(models.SemanticReviewJob).filter_by(status='failed').count() == 1
        assert db.get(models.Post, pid2).is_published
        assert db.query(models.ModerationFlag).count() == 0


def test_local_model_only_manual_and_cannot_override_approval(alice, owner, monkeypatch):
    enable_semantic(monkeypatch)
    pid = post(alice, 'Нейтральный текст для второй проверки')
    monkeypatch.setattr(S, 'analyse', lambda _: {'findings': [{'category': 'scam', 'start': 0, 'end': 11}], 'age_context': 'uncertain', 'verified': False})
    with SessionLocal() as db:
        S.tick(db)
        assert db.get(models.Post, pid).is_published
        flag = db.query(models.ModerationFlag).one()
        assert not flag.held
        fid = flag.id
    owner.post(f'/admin/ai/{fid}/approve')
    with SessionLocal() as db:
        job = db.query(models.SemanticReviewJob).one()
        job.status = 'pending'
        db.commit()
        S.tick(db)
        assert db.query(models.ModerationFlag).count() == 1
        assert db.get(models.ModerationFlag, fid).status == 'approved'


def test_job_second_revision_check_after_inference(alice, monkeypatch):
    enable_semantic(monkeypatch)
    pid = post(alice, 'Обычная публикация для проверки очереди')
    def changed(_):
        with SessionLocal() as other:
            other.get(models.Post, pid).content = 'Текст изменён во время вычислений'
            other.commit()
        return {'findings': [{'category': 'scam', 'start': 0, 'end': 10}], 'age_context': 'literal'}
    monkeypatch.setattr(S, 'analyse', changed)
    with SessionLocal() as db:
        S.tick(db)
        assert db.query(models.SemanticReviewJob).one().status == 'stale'
        assert db.query(models.ModerationFlag).count() == 0


def test_semantic_queue_is_bounded_and_private_content_excluded(alice, monkeypatch):
    enable_semantic(monkeypatch)
    monkeypatch.setattr(config, 'SEMANTIC_REVIEW_DAILY_LIMIT', 1)
    post(alice, 'Первый обычный текст')
    post(alice, 'Второй обычный текст')
    with SessionLocal() as db:
        assert db.query(models.SemanticReviewJob).count() == 1
    alice.post('/post/create', data={'content': 'Только для подписчиков', 'visibility': 'followers'}, headers=J)
    with SessionLocal() as db:
        assert db.query(models.SemanticReviewJob).count() == 1


@pytest.mark.parametrize('url', ['https://api.deepseek.com/v1', 'http://evil.test/v1', 'http://localhost@evil.test/v1', 'http://127.0.0.1:8090/v1?token=x'])
def test_no_remote_inference_endpoint(monkeypatch, url):
    monkeypatch.setattr(config, 'LOCAL_AI_URL', url)
    with pytest.raises(ValueError):
        S.endpoint()


def test_model_output_validation(monkeypatch):
    monkeypatch.setattr(config, 'LOCAL_AI_URL', 'http://127.0.0.1:8090/v1')
    publication = 'Очень хороший день сегодня'
    def respond(request):
        payload = json.loads(request.content)
        assert json.loads(payload['messages'][1]['content'])['publication'] == publication
        result = {'findings': [{'category': 'threat', 'evidence': 'несуществующая цитата'},
                               {'category': 'spam', 'evidence': 'хороший день'}], 'age_context': 'verified'}
        return httpx.Response(200, json={'choices': [{'message': {'content': json.dumps(result)}}]})
    factory = httpx.Client
    monkeypatch.setattr(S.httpx, 'Client', lambda **kw: factory(transport=httpx.MockTransport(respond), **kw))
    result = S.analyse(publication)
    assert len(result['findings']) == 1
    assert result['findings'][0]['category'] == 'spam'
    assert result['age_context'] == 'uncertain' and result['verified'] is False
    assert publication not in json.dumps(result, ensure_ascii=False)


def test_corrupt_toxicity_model_fails_cleanly(tmp_path):
    path = tmp_path / 'bad.bin'
    path.write_bytes(b'NVTX1broken')
    with pytest.raises(ValueError):
        M.load_model(path)


def test_age_edit_clears_obsolete_evidence(alice):
    pid = post(alice, 'Мне тринадцать лет. Люблю плавать!')
    with SessionLocal() as db:
        assert age_assurance.assessment(db, db.query(models.User).filter_by(username='alice').one().id)['band'] == 'below_threshold'
    alice.post(f'/post/{pid}/edit', json={'content': 'Мне 21 год. Люблю плавать!'}, headers=J)
    with SessionLocal() as db:
        uid = db.query(models.User).filter_by(username='alice').one().id
        assert age_assurance.assessment(db, uid)['band'] == 'at_or_above'


def test_edit_uses_new_statement_date_not_original_post_date(alice):
    pid = post(alice, 'Обычная публикация из прошлого')
    with SessionLocal() as db:
        db.get(models.Post, pid).created_at = datetime.utcnow() - timedelta(days=800)
        db.commit()
    alice.post(f'/post/{pid}/edit', json={'content': 'Мне 12 лет'}, headers=J)
    with SessionLocal() as db:
        row = db.query(models.AgeReviewSignal).filter_by(source_id=pid, source_kind='post').one()
        assert json.loads(row.evidence_json)[0]['date'] == datetime.utcnow().date().isoformat()


def test_repetition_signals_are_explainable_and_private_history_excluded(alice):
    from services.moderation_context import behaviour
    with SessionLocal() as db:
        user = db.query(models.User).filter_by(username='alice').one()
        content = 'Одинаковый текст для всех друзей'
        now = datetime.utcnow()
        private = [models.Post(user_id=user.id, content=content, visibility='followers', created_at=now) for _ in range(4)]
        target = models.Post(user_id=user.id, content=content, visibility='all', created_at=now)
        db.add_all(private + [target])
        db.flush()
        assert behaviour(db, 'post', target, user, content) == []
        for p in private:
            p.visibility = 'all'
        db.flush()
        findings = behaviour(db, 'post', target, user, content)
        assert findings[0]['category'] == 'repeat_spam' and findings[0]['score'] == .95


def test_uncertain_semantic_context_reduces_priority_without_verification():
    day = date(2026, 11, 28)
    evidence = A.extract('Мне 12 лет', day)
    evidence[0]['semantic_context'] = 'joke'
    result = A.aggregate(evidence, 14, day)
    assert result['priority'] <= 20
    assert result['verified'] is False


def test_republished_story_still_moderated(alice):
    alice.post('/stories/create', data={'text_overlay': 'Пришли мне код из смс'})
    with SessionLocal() as db:
        sid = db.query(models.Story).one().id
    alice.post(f'/stories/{sid}/again')
    with SessionLocal() as db:
        assert db.query(models.Story).count() == 2
        assert db.query(models.ModerationFlag).filter_by(kind='story').count() == 2


def test_refreshed_age_statement_resets_retention(alice):
    pid = post(alice, 'Мне 12 лет')
    with SessionLocal() as db:
        db.query(models.AgeReviewSignal).one().created_at = datetime.utcnow() - timedelta(days=40)
        db.commit()
    alice.post(f'/post/{pid}/edit', json={'content': 'Сегодня мне исполнилось тринадцать лет'}, headers=J)
    with SessionLocal() as db:
        age_assurance.purge_expired(db)
        db.commit()
        assert db.query(models.AgeReviewSignal).count() == 1
