from database import SessionLocal
import models

J={'X-Requested-With':'fetch'}


def add(username, **kw):
    with SessionLocal() as db:
        uid=db.query(models.User.id).filter_by(username=username).scalar()
        n=models.Notification(user_id=uid,type='system',text='Обновление',**kw)
        db.add(n);db.commit();return n.id


def test_notification_search_unicode_filters_and_no_auto_read(alice,bob):
    with SessionLocal() as db:
        a=db.query(models.User).filter_by(username='alice').one();b=db.query(models.User).filter_by(username='bob').one()
        db.add_all([models.Notification(user_id=a.id,from_user_id=b.id,type='comment',text='ПРИВЕТ из Казани'),
                    models.Notification(user_id=a.id,type='like',text='Привет другое',is_read=True),
                    models.Notification(user_id=b.id,type='comment',text='Чужой ПРИВЕТ')]);db.commit()
    r=alice.get('/notifications?q=привет&unread=1')
    assert r.status_code==200 and 'ПРИВЕТ из Казани' in r.text and 'Чужой ПРИВЕТ' not in r.text and 'Привет другое' not in r.text
    with SessionLocal() as db:
        assert db.query(models.Notification).filter_by(text='ПРИВЕТ из Казани').one().is_read is False
    alice.get('/notifications?q=привет')
    with SessionLocal() as db:assert db.query(models.Notification).filter_by(text='ПРИВЕТ из Казани').one().is_read is True


def test_batch_operations_do_not_touch_another_account_or_promo(alice,bob):
    own=add('alice');other=add('bob')
    r=alice.post('/notifications/selection',json={'ids':[own,other],'action':'read'},headers=J)
    assert r.status_code==200 and r.json()['count']==1
    with SessionLocal() as db:
        assert db.get(models.Notification,own).is_read
        assert not db.get(models.Notification,other).is_read
    alice.post(f'/notifications/{own}/unread',headers=J)
    with SessionLocal() as db:assert not db.get(models.Notification,own).is_read
    alice.post('/notifications/selection',json={'ids':[own,other],'action':'delete'},headers=J)
    with SessionLocal() as db:
        assert db.get(models.Notification,own) is None
        assert db.get(models.Notification,other) is not None
    for payload in [[],{'ids':'bad','action':'read'},{'ids':[True],'action':'read'},{'ids':[1]*151,'action':'delete'}]:
        assert alice.post('/notifications/selection',json=payload,headers=J).status_code==400


def test_clear_read_preserves_unread(alice):
    unread=add('alice');read=add('alice',is_read=True)
    alice.post('/notifications/clear-read')
    with SessionLocal() as db:
        assert db.get(models.Notification,unread) is not None
        assert db.get(models.Notification,read) is None


def test_export_is_private_and_neutralizes_spreadsheet_formula(alice,bob):
    with SessionLocal() as db:
        a=db.query(models.User).filter_by(username='alice').one();b=db.query(models.User).filter_by(username='bob').one()
        db.add_all([models.Notification(user_id=a.id,type='system',text='=HYPERLINK("bad")'),models.Notification(user_id=b.id,type='system',text='Private Bob note')]);db.commit()
    r=alice.get('/notifications/export.csv')
    assert r.status_code==200 and 'no-store' in r.headers['cache-control']
    assert "'=HYPERLINK" in r.text and 'Private Bob note' not in r.text


def test_notification_pagination_preserves_every_row(alice):
    with SessionLocal() as db:
        a=db.query(models.User).filter_by(username='alice').one()
        db.query(models.Notification).filter_by(user_id=a.id).delete()
        db.add_all([models.Notification(user_id=a.id,type='system',text=f'row-{i:03d}') for i in range(63)]);db.commit()
    first=alice.get('/notifications').text
    second=alice.get('/notifications?page=2').text
    assert 'row-062' in first and 'row-000' not in first
    assert 'row-000' in second and 'row-062' not in second
    assert 'Дальше' in first


def test_notification_sort_uses_event_time_not_import_order(alice):
    from datetime import datetime,timedelta
    with SessionLocal() as db:
        uid=db.query(models.User.id).filter_by(username='alice').scalar()
        db.add(models.Notification(user_id=uid,type='system',text='recent-event-marker',created_at=datetime.utcnow()))
        db.flush()
        db.add(models.Notification(user_id=uid,type='system',text='imported-old-marker',created_at=datetime.utcnow()-timedelta(days=100)))
        db.commit()
    page=alice.get('/notifications').text
    assert page.index('recent-event-marker')<page.index('imported-old-marker')
    reverse=alice.get('/notifications?order=old').text
    assert reverse.index('imported-old-marker')<reverse.index('recent-event-marker')
