from datetime import date, datetime, timedelta

import pytest
from sqlalchemy import create_engine, text

import config
import models
from database import SessionLocal
from services import age_assurance as ages
from tests.conftest import make_client, register


def form(**changes):
    data = dict(username="newuser", email="newuser@example.com", password="secret123",
                confirm_password="secret123", agree="1", consent="1", public="1",
                adult="1", birth_date="2000-01-15")
    data.update(changes)
    return data


@pytest.mark.parametrize("value", ["", "2020-02-30", "20000115", "3000-01-01", "1800-01-01", "2000-1-1"])
def test_bad_birth_dates(value):
    with pytest.raises(ValueError):
        ages.parse_birth_date(value, date(2026, 11, 28))


def test_fourteenth_birthday_and_leap_day():
    assert ages.parse_birth_date("2012-11-28", date(2026, 11, 28)) == "2012-11-28"
    with pytest.raises(ValueError, match="14"):
        ages.parse_birth_date("2012-11-29", date(2026, 11, 28))
    assert ages.age_on(date(2012, 2, 29), date(2026, 2, 28)) == 13
    assert ages.age_on(date(2012, 2, 29), date(2026, 3, 1)) == 14


@pytest.mark.parametrize("birth_date", ["", "2020-01-01", "2000-02-30"])
def test_checkbox_cannot_bypass_age(anon, birth_date):
    response = anon.post("/register", data=form(birth_date=birth_date), follow_redirects=False)
    assert response.status_code == 200
    with SessionLocal() as db:
        assert not db.query(models.User).filter_by(username="newuser").first()


def test_date_is_encrypted_and_separate_from_public_profile(alice, anon):
    with SessionLocal() as db:
        user = db.query(models.User).filter_by(username="alice").one()
        assert user.private_birth_date == "2000-01-15"
        assert user.birthday == ""
        assert user.age_policy_version == 1
        raw = db.execute(text("SELECT private_birth_date FROM users WHERE id=:id"), {"id": user.id}).scalar_one()
        assert raw.startswith("enc1:") and "2000-01-15" not in raw
    assert "2000-01-15" not in anon.get("/profile/alice").text
    response = alice.get("/settings/age")
    assert response.status_code == 200 and "2000-01-15" in response.text
    assert response.headers["cache-control"] == "private, no-store"
    assert alice.get("/export-data").json()["profile"]["private_birth_date"] == "2000-01-15"


def test_form_keeps_date_on_error(anon):
    response = anon.post("/register", data=form(username="ab"))
    assert 'name="birth_date" value="2000-01-15"' in response.text
    assert 'type="password" name="password" value=' not in response.text


def incomplete_user(client):
    register(client, "oauthuser")
    with SessionLocal() as db:
        user = db.query(models.User).filter_by(username="oauthuser").one()
        user.private_birth_date = ""
        user.pd_consent_at = None
        user.yandex_id = "synthetic-id"
        db.commit()


def test_oauth_cannot_skip_finish_or_publish(anon):
    incomplete_user(anon)
    response = anon.get("/", follow_redirects=False)
    assert response.status_code == 303 and response.headers["location"] == "/signup/finish"
    assert anon.post("/post/create", data={"content": "bypass"}).status_code == 403
    assert anon.get("/privacy").status_code == 200
    assert anon.post("/signup/finish", data=dict(username="changed", consent="1", public="1", adult="1")).status_code == 200
    with SessionLocal() as db:
        assert db.query(models.User).filter_by(username="oauthuser").one().private_birth_date == ""
        assert not db.query(models.User).filter_by(username="changed").first()
    response = anon.post("/signup/finish", data=dict(username="oauthuser", consent="1", public="1", adult="1", birth_date="2000-01-15"), follow_redirects=False)
    assert response.status_code == 303 and response.headers["location"] == "/welcome"
    assert anon.get("/").status_code == 200


def test_legacy_account_not_locked(alice):
    with SessionLocal() as db:
        user = db.query(models.User).filter_by(username="alice").one()
        user.age_policy_version = 0
        user.private_birth_date = ""
        db.commit()
    assert alice.get("/").status_code == 200


@pytest.mark.parametrize("statement", ['«Мне 12 лет»', 'Моему брату 12 лет', 'Мне 12 лет опыта', 'Я играю в Brawl Stars', 'Мне не 12 лет', 'I am 12 years old, in a play', 'Мне 12 лет?'])
def test_does_not_guess_from_quotes_interests_or_context(alice, statement):
    response = alice.post("/post/create", data={"content": statement}, headers={"X-Requested-With": "fetch"})
    assert response.status_code == 200
    with SessionLocal() as db:
        assert db.query(models.AgeReviewSignal).count() == 0


def signal_post(alice):
    response = alice.post("/post/create", data={"content": "Мне 12 лет."}, headers={"X-Requested-With": "fetch"})
    assert response.status_code == 200, response.text
    with SessionLocal() as db:
        row = db.query(models.AgeReviewSignal).one()
        assert row.stated_age == 12 and row.status == "new"
        user = db.get(models.User, row.user_id)
        assert not user.is_blocked and not user.age_check_requested
        return row.id, row.source_id


def test_human_review_only_and_repeated_requests_idempotent(alice, owner, bob, anon):
    sid, pid = signal_post(alice)
    assert bob.get("/admin/age-reviews").status_code == 403
    assert anon.get("/admin/age-reviews").status_code == 403
    assert bob.post(f"/admin/age-reviews/{sid}", data={"action": "request"}).status_code == 403
    assert "@alice" in owner.get("/admin/age-reviews").text
    for _ in range(2):
        owner.post(f"/admin/age-reviews/{sid}", data={"action": "request"})
    assert "Модератор предложил" in alice.get("/").text
    assert "Persona ещё не подключена" in alice.get("/settings/age").text
    with SessionLocal() as db:
        user = db.query(models.User).filter_by(username="alice").one()
        assert user.age_check_requested and not user.is_blocked
    owner.post(f"/admin/age-reviews/{sid}", data={"action": "dismiss"})
    alice.post(f"/post/{pid}/edit", json={"content": "Мне 12 лет."})
    with SessionLocal() as db:
        assert db.query(models.AgeReviewSignal).count() == 1
        assert db.get(models.AgeReviewSignal, sid).status == "dismissed"
        assert not db.query(models.User).filter_by(username="alice").one().age_check_requested


def test_private_scheduled_and_stories(alice):
    alice.post("/post/create", data={"content": "Мне 12 лет", "visibility": "followers"}, headers={"X-Requested-With": "fetch"})
    alice.post("/stories/create", data={"text_overlay": "Мне 12 лет", "audience": "close"})
    with SessionLocal() as db:
        assert db.query(models.AgeReviewSignal).count() == 0
    alice.post("/stories/create", data={"text_overlay": "Мне 12 лет"})
    with SessionLocal() as db:
        row = db.query(models.AgeReviewSignal).one()
        assert row.source_kind == "story"
        story_id = row.source_id
    alice.post(f"/stories/{story_id}/delete")
    with SessionLocal() as db:
        assert db.query(models.AgeReviewSignal).count() == 0


def test_retention_clears_invitation(alice, owner):
    sid, _ = signal_post(alice)
    owner.post(f"/admin/age-reviews/{sid}", data={"action": "request"})
    with SessionLocal() as db:
        row = db.get(models.AgeReviewSignal, sid)
        row.created_at = datetime.utcnow() - timedelta(days=31)
        db.commit()
        ages.purge_expired(db)
        db.commit()
        assert db.query(models.AgeReviewSignal).count() == 0
        assert not db.query(models.User).filter_by(username="alice").one().age_check_requested


def test_feature_can_be_disabled(alice, monkeypatch):
    monkeypatch.setattr(config, "AGE_REVIEW_ENABLED", False)
    alice.post("/post/create", data={"content": "Мне 12 лет"}, headers={"X-Requested-With": "fetch"})
    with SessionLocal() as db:
        assert db.query(models.AgeReviewSignal).count() == 0


def test_additive_migration_preserves_legacy_users(monkeypatch):
    import migrations
    engine = create_engine("sqlite://")
    with engine.begin() as conn:
        conn.execute(text("CREATE TABLE users (id INTEGER PRIMARY KEY, username VARCHAR)"))
        conn.execute(text("INSERT INTO users (id, username) VALUES (1, 'legacy')"))
    monkeypatch.setattr(migrations, "engine", engine)
    migrations.add_missing_columns()
    assert migrations.add_missing_columns() == []
    with engine.connect() as conn:
        row = conn.execute(text("SELECT username, private_birth_date, age_policy_version FROM users")).one()
        assert tuple(row) == ("legacy", "", 0)
