from datetime import datetime
import models
from database import SessionLocal
from services import age_assurance as ages,age_cohorts,prefs,i18n,timezones


def test_public_comment_evidence_is_invalidated_by_parent_privacy(alice,bob):
    with SessionLocal() as db:
        a=db.query(models.User).filter_by(username='alice').one();b=db.query(models.User).filter_by(username='bob').one()
        p=models.Post(user_id=a.id,content='Public');db.add(p);db.flush()
        comment=models.Comment(user_id=b.id,post_id=p.id,content='Мне 10 лет, я 2016 года рождения и сегодня у меня день рождения')
        db.add(comment);db.flush();ages.observe(db,'comment',comment,b);db.commit()
        assessment=ages.review_assessments(db,[b.id])[b.id]
        assert assessment['assessment']['estimated_min'] is not None
        p.visibility='only_me';db.commit()
        assert not ages.review_assessments(db,[b.id])[b.id]['assessment']['evidence_count']


def test_private_parent_is_never_scanned(alice,bob):
    with SessionLocal() as db:
        a=db.query(models.User).filter_by(username='alice').one();b=db.query(models.User).filter_by(username='bob').one()
        p=models.Post(user_id=a.id,content='Private',visibility='only_me');db.add(p);db.flush()
        c=models.Comment(user_id=b.id,post_id=p.id,content='Мне 10 лет.');db.add(c);db.flush();ages.observe(db,'comment',c,b)
        assert not db.query(models.AgeReviewSignal).filter_by(user_id=b.id).count()
        assert c.id not in [r.id for r in ages.public_comments(db,datetime.utcnow())]


def test_adult_cohort_needs_opt_in_and_excludes_minors(alice):
    from datetime import date
    with SessionLocal() as db:
        u=db.query(models.User).filter_by(username='alice').one();u.private_birth_date='2000-01-01'
        assert age_cohorts.adult_group(u,date(2026,12,6)) is None
        import json
        prefs.replace(u,{'age_affinity':True})
        assert age_cohorts.adult_group(u,date(2026,12,6))==1
        u.private_birth_date='2010-01-01';assert age_cohorts.adult_group(u,date(2026,12,6)) is None


def test_language_negotiation_respects_quality_and_unknown_fallback():
    assert i18n.negotiate('ru;q=0.2,en-US;q=0.9')=='en'
    assert i18n.negotiate('de-DE,zz;q=0.5')=='en'
    assert i18n.negotiate('en;q=0,ru;q=1')=='ru'
