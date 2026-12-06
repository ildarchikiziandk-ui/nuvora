"""Query-volume and result-parity regressions for the hot paths."""

from sqlalchemy import event

import models
from database import SessionLocal, engine
from services import feed, recommend


def test_aggregated_engagement_matches_previous_scoring(alice, bob):
    with SessionLocal() as db:
        a = db.query(models.User).filter_by(username='alice').one()
        b = db.query(models.User).filter_by(username='bob').one()
        posts = [models.Post(user_id=a.id, content=f'post {i}', views=17 * i) for i in range(5)]
        db.add_all(posts); db.flush()
        for p in posts[1:]:
            db.add_all([models.Like(user_id=b.id,post_id=p.id), models.Whale(user_id=b.id,post_id=p.id),
                        models.Comment(user_id=b.id,post_id=p.id,content='comment'),
                        models.Reaction(user_id=b.id,post_id=p.id,emoji='x')])
        db.commit()
        expected = {p.id:len(p.likes)+len(p.comments)*2+len(p.whales)*1.5+len(p.reactions)+(p.views or 0)*.02 for p in posts}
        db.expire_all()
        queries=[]
        def count(*args): queries.append(args[2])
        event.listen(engine,'before_cursor_execute',count)
        try:
            # Hydrate scalar rows before the measured aggregate operation.
            pool=db.query(models.Post).filter(models.Post.id.in_(expected)).all()
            queries.clear()
            actual=recommend.engagement_scores(db,pool)
            assert actual == expected
            assert len(queries)==1
            assert all('GROUP BY' in q for q in queries)
        finally:event.remove(engine,'before_cursor_execute',count)


def test_recommendation_only_hydrates_displayed_cards(anon):
    with SessionLocal() as db:
        author=models.User(username='writer',name='Writer',email='writer@example.com',password='not-used')
        db.add(author);db.flush()
        db.add_all([models.Post(user_id=author.id,content=f'Post #{i}') for i in range(80)])
        db.commit()
        shown,more,_=feed.get_feed(db,None,'foryou',1)
        assert shown and more
        from sqlalchemy import inspect
        for post in shown:
            assert 'likes' in inspect(post).unloaded
            assert 'comments' in inspect(post).unloaded
        assert len(shown)<80
        assert not any(isinstance(v,models.Comment) for v in db.identity_map.values())


def test_recommendation_cache_is_bounded_and_lru():
    recommend._cache.clear()
    for i in range(recommend._CACHE_LIMIT):recommend._cache_write(i,(0,{}))
    recommend._cache_read(0)
    recommend._cache_write('next',(0,{}))
    assert len(recommend._cache)==recommend._CACHE_LIMIT
    assert 0 in recommend._cache and 1 not in recommend._cache
    recommend._cache.clear()


def test_recommendation_cache_survives_parallel_eviction_and_invalidation():
    from concurrent.futures import ThreadPoolExecutor
    recommend._cache.clear()
    def work(worker):
        for i in range(1200):
            key=worker*1200+i
            recommend._cache_write(key,(0,{}))
            recommend._cache_read(key)
            if i%7==0:recommend.invalidate(key)
    with ThreadPoolExecutor(max_workers=8) as pool:list(pool.map(work,range(8)))
    assert len(recommend._cache)<=recommend._CACHE_LIMIT
    recommend._cache.clear()


def test_deleted_candidate_during_ranking_does_not_break_feed(anon,monkeypatch):
    with SessionLocal() as db:
        writer=models.User(username='vanishing_writer',name='Writer',email='vanishing@example.com',password='not-used')
        db.add(writer);db.flush()
        db.add_all([models.Post(user_id=writer.id,content=f'Candidate {i}') for i in range(30)]);db.commit()
        original=recommend.rank
        removed=[]
        def rank_and_remove(*args):
            ranked=original(*args)
            if ranked:
                removed.append(ranked[0][0].id)
                db.query(models.Post).filter_by(id=removed[-1]).delete(synchronize_session=False)
                db.flush()
            return ranked
        monkeypatch.setattr(recommend,'rank',rank_and_remove)
        shown,_,_=feed.get_feed(db,None,'foryou',1)
        assert removed and shown
        assert all(p.id not in removed for p in shown)


def test_local_storage_identity_is_stable_and_not_controlled_by_imported_preferences():
    from packs.v4 import account_preferences
    from types import SimpleNamespace
    first=SimpleNamespace(id=10,username='first',prefs='{"_account_id":999}')
    renamed=SimpleNamespace(id=10,username='renamed',prefs='{}')
    reclaimed=SimpleNamespace(id=11,username='first',prefs='{}')
    assert account_preferences(first)['_account_id']==10
    assert account_preferences(renamed)['_account_id']==10
    assert account_preferences(reclaimed)['_account_id']==11


def test_card_summaries_keep_exact_counts_and_latest_comment_without_full_collections(alice,bob):
    from datetime import datetime, timedelta
    from sqlalchemy import inspect
    with SessionLocal() as db:
        a=db.query(models.User).filter_by(username='alice').one();b=db.query(models.User).filter_by(username='bob').one()
        p=models.Post(user_id=a.id,content='Проверка полноценной карточки')
        db.add(p);db.flush();pid=p.id
        db.add(models.Like(user_id=b.id,post_id=pid));db.add(models.Whale(user_id=b.id,post_id=pid))
        # Largest ID is older: timestamp determines the preview, as before.
        db.add(models.Comment(user_id=b.id,post_id=pid,content='Самый свежий комментарий',created_at=datetime.utcnow()))
        db.flush()
        db.add(models.Comment(user_id=b.id,post_id=pid,content='Импортированный старый',created_at=datetime.utcnow()-timedelta(days=3)))
        db.commit();db.expunge_all()
        p=db.query(models.Post).options(*feed.CARD_LOAD).filter_by(id=pid).one()
        feed.card_summaries(db,[p])
        assert p._card_stats['likes']==1 and p._card_stats['whales']==1 and p._card_stats['comments']==2
        assert p._card_stats['last'].content=='Самый свежий комментарий'
        assert {'comments','likes','whales'} <= inspect(p).unloaded
        assert len([v for v in db.identity_map.values() if isinstance(v,models.Comment)])==1
    body=alice.get('/?tab=following').text
    assert 'Самый свежий комментарий' in body
    assert 'Импортированный старый' not in body
