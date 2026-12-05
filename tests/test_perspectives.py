from database import SessionLocal
from packs.v4.perspectives import Question, Answer, Report
import models

QUESTION = 'Что бы вы изменили в нашем городе первым?'
FIRST = 'Сначала я бы сделал безопасные переходы возле школ.'
SECOND = 'Я бы добавил больше удобных мест для прогулок и отдыха.'


def create(client):
    r=client.post('/perspectives/create',data={'title':QUESTION,'context':'Без рейтинга ответов'},follow_redirects=False)
    assert r.status_code==303,r.text
    return r.headers['location']


def test_independent_answers_never_leak_before_participation(alice,bob,anon):
    url=create(alice)
    assert bob.post(url+'/answer',data={'text':SECOND},follow_redirects=False).status_code==303
    assert SECOND not in alice.get(url).text  # creator cannot peek either
    assert anon.get(url,follow_redirects=False).status_code==303
    assert alice.post(url+'/answer',data={'text':FIRST},follow_redirects=False).status_code==303
    r=alice.get(url)
    assert FIRST in r.text and SECOND in r.text
    assert r.headers['cache-control']=='private, no-store'
    assert alice.post(url+'/answer',data={'text':'Это уже переписанный ответ после открытия чужих мыслей.'}).status_code==409


def test_withdraw_erases_and_revokes_reveal(alice,bob):
    url=create(alice)
    alice.post(url+'/answer',data={'text':FIRST})
    bob.post(url+'/answer',data={'text':SECOND})
    alice.post(url+'/withdraw')
    assert SECOND not in alice.get(url).text
    assert FIRST not in bob.get(url).text
    assert 'Ваш ответ скрыт или удалён' in alice.get(url).text
    assert alice.post(url+'/answer',data={'text':FIRST}).status_code==409
    with SessionLocal() as db:
        a=db.query(Answer).filter_by(user_id=db.query(models.User).filter_by(username='alice').one().id).one()
        assert a.hidden and a.text==''


def test_privacy_and_two_way_blocks_apply_to_questions_and_answers(alice,bob):
    url=create(alice)
    alice.post(url+'/answer',data={'text':FIRST})
    bob.post(url+'/answer',data={'text':SECOND})
    with SessionLocal() as db:
        b=db.query(models.User).filter_by(username='bob').one();b.is_private=True;db.commit()
    assert SECOND not in alice.get(url).text
    with SessionLocal() as db:
        a=db.query(models.User).filter_by(username='alice').one()
        b=db.query(models.User).filter_by(username='bob').one()
        db.add(models.Follow(follower_id=a.id,following_id=b.id));db.commit()
    assert SECOND in alice.get(url).text
    with SessionLocal() as db:
        a=db.query(models.User).filter_by(username='alice').one();b=db.query(models.User).filter_by(username='bob').one()
        db.add(models.UserBlock(blocker_id=b.id,blocked_id=a.id));db.commit()
    assert SECOND not in alice.get(url).text
    assert bob.get(url).status_code==404
    assert QUESTION not in bob.get('/perspectives').text


def test_only_author_can_close_delete_and_closed_questions_reject_answers(alice,bob):
    url=create(alice)
    assert bob.post(url+'/close').status_code==403
    assert bob.post(url+'/delete').status_code==403
    alice.post(url+'/close')
    assert bob.post(url+'/answer',data={'text':SECOND}).status_code==409
    alice.post(url+'/delete')
    assert bob.get(url).status_code==404


def test_reports_require_participation_and_moderator_actions(owner,alice,bob):
    url=create(alice);bob.post(url+'/answer',data={'text':SECOND})
    with SessionLocal() as db:aid=db.query(Answer.id).scalar()
    assert alice.post(f'/perspectives/answers/{aid}/report',data={'reason':'Не согласен с формулировкой'}).status_code==403
    alice.post(url+'/answer',data={'text':FIRST})
    for _ in range(2):
        alice.post(f'/perspectives/answers/{aid}/report',data={'reason':'Прошу проверить формулировку'})
    with SessionLocal() as db:
        assert db.query(Report).count()==1
        rid=db.query(Report.id).scalar()
    assert alice.post(f'/perspectives/reports/{rid}/dismiss').status_code==403
    assert alice.get('/perspectives/reports').status_code==403
    assert SECOND in owner.get('/perspectives/reports').text
    assert alice.post(f'/perspectives/answers/{aid}/hide').status_code==403
    owner.post(f'/perspectives/answers/{aid}/hide')
    assert SECOND not in alice.get(url).text
    owner.post(f'/perspectives/reports/{rid}/dismiss')
    with SessionLocal() as db:assert db.query(Report).count()==0


def test_validation_rate_limit_and_safe_html(alice):
    assert alice.post('/perspectives/create',data={'title':'tiny'}).status_code==400
    url=create(alice)
    assert alice.post(url+'/answer',data={'text':'a'*3001}).status_code==400
    text='<script>alert("unsafe")</script> Это просто текст ответа.'
    alice.post(url+'/answer',data={'text':text})
    body=alice.get(url).text
    assert '<script>alert("unsafe")</script>' not in body and '&lt;script&gt;' in body
    for _ in range(4):create(alice)
    assert alice.post('/perspectives/create',data={'title':QUESTION}).status_code==429


def test_automatic_moderation_rejects_risky_text(alice,monkeypatch):
    from packs.v4 import perspectives
    monkeypatch.setattr(perspectives.config,'MODERATION_ENABLED',True)
    monkeypatch.setattr(perspectives.moderation,'check',lambda text:{'score':1})
    assert alice.post('/perspectives/create',data={'title':QUESTION}).status_code==400
    with SessionLocal() as db:assert db.query(Question).count()==0


def test_account_deletion_cleans_new_tables(alice,bob):
    url=create(alice);alice.post(url+'/answer',data={'text':FIRST});bob.post(url+'/answer',data={'text':SECOND})
    with SessionLocal() as db:
        from routers.settings import purge_user
        purge_user(db,db.query(models.User).filter_by(username='alice').one())
    with SessionLocal() as db:
        assert db.query(Question).count()==0 and db.query(Answer).count()==0 and db.query(Report).count()==0


def test_question_deletion_erases_response_text(alice,bob):
    url=create(alice);bob.post(url+'/answer',data={'text':SECOND});alice.post(url+'/delete')
    with SessionLocal() as db:
        assert db.query(Answer).one().text==''
        assert db.query(Question).one().context==''


def test_hidden_answers_cannot_be_reported_by_guessing_id(alice,bob):
    url=create(alice);alice.post(url+'/answer',data={'text':FIRST});bob.post(url+'/answer',data={'text':SECOND})
    with SessionLocal() as db:
        answer=db.query(Answer).filter(Answer.text==SECOND).one();aid=answer.id
        answer.hidden=True;db.commit()
    assert alice.post(f'/perspectives/answers/{aid}/report',data={'reason':'Недоступный ответ'}).status_code==404


def test_export_contains_only_own_answers_and_private_no_store(alice,bob):
    url=create(alice);alice.post(url+'/answer',data={'text':FIRST});bob.post(url+'/answer',data={'text':SECOND})
    result=alice.get('/perspectives/export')
    assert result.status_code==200
    assert FIRST in result.text and SECOND not in result.text
    assert result.headers['cache-control']=='private, no-store'
    assert 'attachment' in result.headers['content-disposition']


def test_conflict_after_rollback_renders_error_with_live_auth_session(alice):
    url=create(alice);alice.post(url+'/answer',data={'text':FIRST})
    # IntegrityError rolls back and expires the cached user. Error renderer uses another DB session.
    conflict=alice.post(url+'/answer',data={'text':FIRST})
    assert conflict.status_code==409
    assert alice.get('/perspectives').status_code==200
