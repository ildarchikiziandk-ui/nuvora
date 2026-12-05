from datetime import date,timedelta,datetime
import json
import pytest
from services import age_evidence as A, age_assurance as ages
from database import SessionLocal
import models


@pytest.mark.parametrize('text,expected',[("I'm thirteen years old.",13),('I am twenty-one years old.',21),('Мне 13.',13),('Я 2013 года рождения.',12)])
def test_additional_direct_statements(text,expected):
    assert A.extract(text,date(2026,12,5))[0]['lower']==expected


@pytest.mark.parametrize('text',['Завтра мне 13 лет.','Мне 13 лет будет завтра.','Не мне 13 лет, а брату.','Мне 13 лет — это неправда.','Допустим, мне 13 лет.','Мне 13 очков добавили.','I am 13 years old in a play.'])
def test_false_current_age_claims_are_excluded(text):
    assert A.extract(text,date(2026,12,5))==[]


@pytest.mark.parametrize('text,expected',[('Мне уже 13 лет.',13),('Мне всего лишь 12 лет.',12),('Мне сейчас 13 лет.',13),('Мне только 12.',12),('13 лет мне.',13),('Я в 2013 году родился.',12),('Мой год рождения — 2013.',12),('Год рождения: 2013.',12),('I just turned 13.',13),('My age is 13.',13),('im 13 years old.',13),("I'm only thirteen years old.",13),('I am already thirteen years old.',13)])
def test_more_direct_statement_forms_are_recognized(text,expected):
    assert A.extract(text,date(2026,12,5))[0]['lower']==expected


@pytest.mark.parametrize('text',['Мне исполнилось 13 в прошлом году.','I just turned 13 last year.','Мне 13 лет в 2020 году.','Его год рождения: 2013.','Мне уже не 13 лет.','I just turned 13 in 2020.'])
def test_past_tense_and_third_person_age_claims_are_excluded(text):
    assert A.extract(text,date(2026,12,5))==[]


def test_intersection_is_used_instead_of_union():
    day=date(2026,12,5)
    data=A.extract('Мне 13 лет.',day)+A.extract('Я родился в 2013 году.',day-timedelta(days=1))
    result=A.aggregate(data,14,day)
    assert result['estimated_age']==13 and result['estimated_min']==result['estimated_max']==13
    assert result['confidence']=='moderate' and not result['verified'] and not result['calibrated']


def test_no_midpoint_when_claims_disagree_or_context_uncertain():
    day=date(2026,12,5)
    data=A.extract('Мне 12 лет.',day)+A.extract('Мне 30 лет.',day)
    assert A.aggregate(data,14,day)['estimated_age'] is None
    data=A.extract('Мне 12 лет.',day);data[0]['semantic_context']='joke'
    result=A.aggregate(data,14,day)
    assert result['estimate_status']=='uncertain' and result['estimated_min'] is None


def test_explicit_birthday_is_narrower_than_general_claim():
    day=date(2026,12,5)
    exact=A.extract('Сегодня мне исполнилось 13 лет!',day)
    assert len(exact)==1 and exact[0]['kind']=='birthday_exact'
    assert A.current_range(exact[0],day+timedelta(days=10))==(13,13)
    assert A.current_range(A.extract('Мне 13 лет.',day)[0],day+timedelta(days=10))==(13,14)


def test_latest_duplicate_is_used_without_inflating_evidence():
    day=date(2026,12,5)
    old=A.extract('Мне 13 лет.',day-timedelta(days=10));fresh=A.extract('Мне 13 лет.',day)
    first=A.aggregate(old+fresh,14,day);second=A.aggregate(fresh+old,14,day)
    assert first==second and first['evidence_count']==1 and first['confidence']=='limited'
    assert first['estimated_age']==13


def post(client,text='Мне 12 лет.'):
    assert client.post('/post/create',data={'content':text},headers={'X-Requested-With':'fetch'}).status_code==200
    with SessionLocal() as db:
        row=db.query(models.AgeReviewSignal).order_by(models.AgeReviewSignal.id.desc()).first()
        return row.id,row.source_id,row.user_id


def test_estimate_and_declared_age_are_separate_and_restricted(alice,owner,bob):
    post(alice)
    page=owner.get('/admin/age-reviews?username=alice')
    assert page.status_code==200 and 'Предполагаемый возраст' in page.text and '12 лет' in page.text
    assert 'Возраст из даты' in page.text and '2000-01-15' not in page.text
    assert 'Есть расхождение' in page.text and page.headers['cache-control']=='private, no-store'
    assert bob.get('/admin/age-reviews?username=alice').status_code==403
    assert 'Предполагаемый возраст' not in bob.get('/profile/alice').text


def test_all_ages_and_no_data_lookup(alice,owner,bob):
    post(alice,'Мне 25 лет.')
    assert 'card age-review-person' not in owner.get('/admin/age-reviews').text
    page=owner.get('/admin/age-reviews?scope=all')
    assert '@alice' in page.text and '25 лет' in page.text
    assert 'Не определён' in owner.get('/admin/age-reviews?username=bob').text


@pytest.mark.parametrize('mutation',['private','changed','expired'])
def test_unavailable_evidence_is_removed_and_cannot_trigger_invitation(alice,owner,mutation):
    sid,pid,uid=post(alice)
    with SessionLocal() as db:
        p=db.get(models.Post,pid)
        if mutation=='private':p.visibility='followers'
        elif mutation=='changed':p.content='Мне 30 лет.'
        else:p.expires_at=datetime.utcnow()-timedelta(seconds=1)
        db.commit()
    owner.post(f'/admin/age-reviews/{sid}',data={'action':'request'})
    with SessionLocal() as db:
        assert db.get(models.AgeReviewSignal,sid) is None
        assert not db.get(models.User,uid).age_check_requested


def test_privacy_change_withdraws_existing_invitation(alice,owner):
    sid,_,uid=post(alice)
    owner.post(f'/admin/age-reviews/{sid}',data={'action':'request'})
    with SessionLocal() as db:
        u=db.get(models.User,uid);u.is_private=True;db.commit()
    page=owner.get('/admin/age-reviews?username=alice')
    assert 'Не определён' in page.text
    with SessionLocal() as db:assert not db.get(models.User,uid).age_check_requested


def test_adult_claim_does_not_send_underage_invitation(alice,owner):
    sid,_,uid=post(alice,'Мне 25 лет.')
    owner.post(f'/admin/age-reviews/{sid}',data={'action':'request'})
    with SessionLocal() as db:
        assert db.get(models.AgeReviewSignal,sid).status=='new'
        assert not db.get(models.User,uid).age_check_requested


def test_local_day_is_used_for_exact_birthday(alice,monkeypatch):
    class Clock(datetime):
        @classmethod
        def utcnow(cls):return cls(2026,12,4,22,30)
    monkeypatch.setattr(ages,'datetime',Clock)
    with SessionLocal() as db:
        user=db.query(models.User).filter_by(username='alice').one();uid=user.id
        user.prefs=json.dumps({'timezone':'krasnoyarsk'})
        source=models.Post(user_id=uid,content='Сегодня мне исполнилось 13 лет!',created_at=Clock.utcnow())
        db.add(source);db.flush();ages.observe(db,'post',source,user);db.commit()
        report=ages.review_assessments(db,[uid])[uid]['assessment']
        assert report['estimated_age']==13
        evidence=json.loads(db.query(models.AgeReviewSignal).one().evidence_json)
        assert evidence[0]['date']=='2026-12-05'


def test_birth_year_uses_calendar_bounds_at_new_year():
    day=date(2026,12,30)
    evidence=A.extract('Я родился в 2012 году.',day)
    result=A.aggregate(evidence,14,date(2027,1,1))
    assert result['estimated_min']==14 and result['estimated_max']==15
    assert result['band']=='at_or_above'
    exact=A.aggregate(A.extract('Я родился в 2012 году.',date(2026,12,31)),14,date(2026,12,31))
    assert exact['estimated_age']==14


def test_assessment_batch_has_bounded_queries_for_many_sources():
    from sqlalchemy import event
    from database import engine
    import hashlib
    now=datetime.utcnow()
    with SessionLocal() as db:
        users=[models.User(username=f'age_user_{i}',email=f'age_user_{i}@example.com',password='not-used',age_policy_version=1) for i in range(20)]
        db.add_all(users);db.flush();ids=[u.id for u in users]
        for user in users:
            for i in range(4):
                content=f'Мне 13 лет. Запись {i}.'
                source=models.Post(user_id=user.id,content=content,created_at=now)
                db.add(source);db.flush()
                db.add(models.AgeReviewSignal(user_id=user.id,source_kind='post',source_id=source.id,stated_age=13,
                    source_hash=hashlib.sha256(content.encode()).hexdigest(),created_at=now))
        db.commit();db.expunge_all()
        queries=[]
        def count(*args):queries.append(args[2])
        event.listen(engine,'before_cursor_execute',count)
        try:report=ages.review_assessments(db,ids)
        finally:event.remove(engine,'before_cursor_execute',count)
        assert len(queries)<=6
        assert all(report[uid]['assessment']['estimated_age']==13 for uid in ids)


def test_today_in_unrelated_clause_is_not_an_exact_birthday():
    day=date(2026,12,5)
    item=A.extract('Сегодня работаю, мне исполнилось 13 лет в июле.',day)[0]
    assert item['kind']=='age'
    assert A.current_range(item,day+timedelta(days=10))==(13,14)


@pytest.mark.parametrize('text',["I turned thirteen today.",'Today I turned thirteen years old!'])
def test_english_exact_birthday(text):
    day=date(2026,12,5)
    items=A.extract(text,day)
    assert items and items[0]['kind']=='birthday_exact'
    assert A.current_range(items[0],day+timedelta(days=5))==(13,13)


@pytest.mark.parametrize('text',['В 2020 году мне 13 лет.','In 2020 I am 13 years old.'])
def test_old_year_context_is_not_present_age(text):
    assert not A.extract(text,date(2026,12,5))


def test_active_review_is_not_buried_and_can_be_closed(alice,owner):
    sid,_,uid=post(alice)
    owner.post(f'/admin/age-reviews/{sid}',data={'action':'request'})
    with SessionLocal() as db:
        db.get(models.AgeReviewSignal,sid).created_at=datetime.utcnow()-timedelta(days=2)
        for i in range(90):
            source=models.Post(user_id=uid,content='Мне 13 лет.')
            db.add(source);db.flush()
            db.add(models.AgeReviewSignal(user_id=uid,source_kind='post',source_id=source.id,stated_age=13))
        db.commit()
        assert sid in ages.review_assessments(db,[uid])[uid]['valid_ids']
    owner.post(f'/admin/age-reviews/{sid}',data={'action':'dismiss'})
    with SessionLocal() as db:
        assert db.get(models.AgeReviewSignal,sid).status=='dismissed'
        assert not db.get(models.User,uid).age_check_requested


def test_legacy_account_actual_birthday_post_reaches_default_queue(alice,owner):
    with SessionLocal() as db:
        u=db.query(models.User).filter_by(username='alice').one()
        u.age_policy_version=0;u.private_birth_date='';db.commit()
    assert alice.post('/post/create',data={'content':'Мне исполнилось 10'},headers={'X-Requested-With':'fetch'}).status_code==200
    page=owner.get('/admin/age-reviews')
    assert '@alice' in page.text and '10 лет' in page.text
    with SessionLocal() as db:
        u=db.query(models.User).filter_by(username='alice').one()
        assert u.age_policy_version==0 and not u.is_blocked and not u.age_check_requested


def test_profile_birthday_alone_is_shown_in_default_queue(alice,owner):
    today=ages.utc_today()
    birthday=today.replace(year=today.year-10).isoformat()
    assert alice.post('/settings/profile',data={'birthday':birthday,'name':'Alice'}).status_code==200
    with SessionLocal() as db:
        assert not db.query(models.AgeReviewSignal).count()
    page=owner.get('/admin/age-reviews')
    assert '@alice' in page.text and 'Возраст из даты рождения в профиле' in page.text and '10 лет' in page.text
    assert 'В профиле указан возраст младше' in page.text
    assert 'Не определён' in page.text


def test_disabled_collection_is_visible_to_moderator(owner,monkeypatch):
    import config
    monkeypatch.setattr(config,'AGE_REVIEW_ENABLED',False)
    assert 'Сбор новых текстовых сигналов выключен' in owner.get('/admin/age-reviews').text


def test_manual_recheck_recovers_missed_post_but_not_private_or_old(alice,owner,bob):
    with SessionLocal() as db:
        u=db.query(models.User).filter_by(username='alice').one();u.age_policy_version=0
        db.add_all([models.Post(user_id=u.id,content='Мне исполнилось 10'),
                    models.Post(user_id=u.id,content='Мне 30 лет',visibility='followers'),
                    models.Post(user_id=u.id,content='Мне 40 лет',created_at=datetime.utcnow()-timedelta(days=31))]);db.commit()
    assert bob.post('/admin/age-recheck',data={'username':'alice'}).status_code==403
    r=owner.post('/admin/age-recheck',data={'username':'alice'})
    assert r.status_code==200 and '10 лет' in r.text
    with SessionLocal() as db:
        assert db.query(models.AgeReviewSignal).count()==1
    owner.post('/admin/age-recheck',data={'username':'alice'})
    with SessionLocal() as db:assert db.query(models.AgeReviewSignal).count()==1


def test_exact_screenshot_text_for_legacy_account(alice,owner):
    with SessionLocal() as db:
        u=db.query(models.User).filter_by(username='alice').one();u.age_policy_version=0;db.commit()
    text='Мне 10 лет, я 2016 года рождения и сегодня у меня день рождения'
    assert alice.post('/post/create',data={'content':text},headers={'X-Requested-With':'fetch'}).status_code==200
    page=owner.get('/admin/age-reviews?username=alice')
    assert '10 лет' in page.text and 'Учтено утверждений: 2' in page.text


def test_profile_bio_is_observed_and_withdrawn_on_edit(alice,owner):
    with SessionLocal() as db:
        u=db.query(models.User).filter_by(username='alice').one();u.age_policy_version=0;db.commit()
    alice.post('/settings/profile',data={'bio':'Мне всего лишь 10 лет','name':'Alice'})
    page=owner.get('/admin/age-reviews')
    assert '@alice' in page.text and '10 лет' in page.text and 'О себе' in page.text
    alice.post('/settings/profile',data={'bio':'Привет всем','name':'Alice'})
    with SessionLocal() as db:assert not db.query(models.AgeReviewSignal).filter_by(source_kind='profile').count()


def test_legacy_story_is_observed_but_close_story_is_not(alice,owner):
    with SessionLocal() as db:
        u=db.query(models.User).filter_by(username='alice').one();u.age_policy_version=0;db.commit()
    alice.post('/stories/create',data={'text_overlay':'Мне исполнилось 10','audience':'close'})
    with SessionLocal() as db:assert not db.query(models.AgeReviewSignal).count()
    alice.post('/stories/create',data={'text_overlay':'Мне исполнилось 10','audience':'all'})
    page=owner.get('/admin/age-reviews')
    assert '@alice' in page.text and '10 лет' in page.text and 'История' in page.text


def test_profile_and_post_conflict_is_not_silently_averaged(alice,owner):
    alice.post('/settings/profile',data={'bio':'Мне 30 лет','name':'Alice'})
    post(alice,'Мне 10 лет')
    page=owner.get('/admin/age-reviews?username=alice')
    assert 'Есть противоречия' in page.text and 'Не определён' in page.text


def test_private_profile_bio_does_not_create_signal(alice,owner):
    with SessionLocal() as db:
        u=db.query(models.User).filter_by(username='alice').one();u.is_private=True;db.commit()
    alice.post('/settings/profile',data={'bio':'Мне 10 лет','name':'Alice'})
    with SessionLocal() as db:assert not db.query(models.AgeReviewSignal).count()


def test_manual_notice_without_signal_persists_and_can_be_withdrawn(owner,bob):
    with SessionLocal() as db:uid=db.query(models.User).filter_by(username='bob').one().id
    r=owner.post(f'/admin/age-notice/{uid}',data={'reason':'Пользователь сообщил возраст в обращении'})
    assert r.status_code==200 and 'Ручное уведомление' in r.text
    assert 'признаки возможного возраста' in bob.get('/settings/age').text
    with SessionLocal() as db:
        u=db.get(models.User,uid);ages.refresh_request(db,uid);db.commit()
        assert u.age_check_requested and not u.is_blocked
        assert not db.query(models.AgeReviewSignal).count()
    assert '@bob' in owner.get('/admin/age-reviews').text
    owner.post(f'/admin/age-notice/{uid}',data={'action':'withdraw'})
    with SessionLocal() as db:assert not db.get(models.User,uid).age_check_requested


def test_manual_notice_requires_moderator_and_reason(alice,bob,owner):
    with SessionLocal() as db:uid=db.query(models.User).filter_by(username='bob').one().id
    assert alice.post(f'/admin/age-notice/{uid}',data={'reason':'test'}).status_code==403
    assert owner.post(f'/admin/age-notice/{uid}',data={}).status_code==400


def test_manual_withdrawal_does_not_remove_active_source_request(alice,owner):
    sid,pid,uid=post(alice)
    owner.post(f'/admin/age-reviews/{sid}',data={'action':'request'})
    owner.post(f'/admin/age-notice/{uid}',data={'reason':'Ручная проверка'})
    owner.post(f'/admin/age-notice/{uid}',data={'action':'withdraw'})
    with SessionLocal() as db:assert db.get(models.User,uid).age_check_requested


def test_connection_diagnostics_is_public_read_only(anon):
    page=anon.get('/connection-check')
    assert page.status_code==200 and page.headers['cache-control']=='no-store'
    assert '/healthz' in page.text and '/feed/more' in page.text
    assert 'credentials' in page.text and '15 секунд' in page.text
