"""Возраст со слов пользователя и ограниченные сигналы для ручного разбора.

Здесь нет определения возраста по лицу, интересам, времени активности или манере
письма. Число в тексте — утверждение, а не измерение возраста человека.
"""
import re
import json
import hashlib
from datetime import date, datetime, timedelta, timezone

import config
import models
from services import prefs

POLICY_VERSION = 1
RETENTION_DAYS = 30
# Намеренно узко: самостоятельная фраза от первого лица, без цитат и продолжений.
# Даже «мне 12 лет» может быть шуткой; сигнал никогда сам не ограничивает аккаунт.
STATEMENT = re.compile(r"^\s*(?:мне\s+([1-9]\d?)\s+(?:лет|год|года)|i\s+am\s+([1-9]\d?)\s+years?\s+old)[.!]?\s*$", re.I)


def utc_today():
    return datetime.now(timezone.utc).date()


def age_on(born, today):
    return today.year - born.year - ((today.month, today.day) < (born.month, born.day))


def parse_birth_date(value, today=None):
    today = today or utc_today()
    value = (value or "").strip()
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        raise ValueError("Укажите дату рождения полностью: день, месяц и год.")
    try:
        born = date.fromisoformat(value)
    except ValueError:
        raise ValueError("Проверьте дату рождения: такой даты нет.") from None
    if born > today or age_on(born, today) > 120:
        raise ValueError("Проверьте дату рождения.")
    if age_on(born, today) < config.MIN_AGE:
        raise ValueError(f"Регистрация доступна с {config.MIN_AGE} лет. Если дата указана ошибочно, исправьте её.")
    return born.isoformat()


def form_context():
    return {"birth_date_max": utc_today().isoformat()}


def incomplete(user):
    return bool(user and user.age_policy_version >= POLICY_VERSION and not user.private_birth_date)


def observe(db, kind, source, user):
    """Только новый открытый текст; без внешних API, фото, OCR и личных сообщений.

    Вызывается до commit в той же транзакции; уникальность источника подавляет
    повторы. Возраст ниже порога лишь попадает в очередь ручного разбора.
    """
    if not config.AGE_REVIEW_ENABLED or user.age_policy_version < POLICY_VERSION:
        return
    if user.is_private or user.is_paused or prefs.get(user, "guests_hidden"):
        return
    now = datetime.utcnow()
    if kind == "post":
        if (source.visibility != "all" or not source.is_published or source.is_repost
                or source.is_archived or source.scheduled_at or source.community_id
                or (source.expires_at and source.expires_at <= now)):
            return
        text = source.content or ""
    elif kind == "story":
        if (source.audience != "all" or user.who_can_see_stories != "all"
                or source.expires_at <= now):
            return
        text = source.text_overlay or ""
    else:
        return
    from services import age_evidence
    from services.semantic_review import enqueue
    enqueue(db, kind, source, user)
    evidence = age_evidence.extract(text, (getattr(source, "edited_at", None) or source.created_at or now).date())
    digest = hashlib.sha256(text.encode()).hexdigest()
    db.flush()
    row = db.query(models.AgeReviewSignal).filter_by(source_kind=kind, source_id=source.id).first()
    if row and row.source_hash == digest:
        return
    if not evidence:
        if row:
            uid = row.user_id
            db.delete(row)
            db.flush()
            refresh_request(db, uid)
        return
    if not row:
        row = models.AgeReviewSignal(user_id=user.id, source_kind=kind, source_id=source.id)
        db.add(row)
    row.stated_age = min(e['lower'] for e in evidence)
    row.evidence_json = json.dumps(evidence)
    row.source_hash = digest
    row.created_at = now
    row.status = 'new'
    db.flush()
    refresh_request(db, user.id)


def assessment(db, user_id):
    from services import age_evidence
    now = datetime.utcnow()
    rows = db.query(models.AgeReviewSignal).filter(
        models.AgeReviewSignal.user_id == user_id,
        models.AgeReviewSignal.status.in_(("new", "requested")),
        models.AgeReviewSignal.created_at >= now - timedelta(days=RETENTION_DAYS)
    ).order_by(models.AgeReviewSignal.created_at.desc()).limit(80).all()
    items = []
    for row in rows:
        try:
            data = json.loads(row.evidence_json or '[]')
            if isinstance(data, list):
                items.extend(data[:4])
        except (ValueError, TypeError):
            pass
        if not row.evidence_json:  # совместимость с первым этапом
            items.append({'lower': row.stated_age, 'upper': row.stated_age,
                          'kind': 'age', 'date': row.created_at.date().isoformat(),
                          'fingerprint': f'legacy:{row.id}'})
    return age_evidence.aggregate(items, config.MIN_AGE, now.date())


def purge_expired(db):
    """Удаляем сигналы через 30 дней; сырой текст и фото никогда не копируем."""
    cutoff = datetime.utcnow() - timedelta(days=RETENTION_DAYS)
    user_ids = {row.user_id for row in db.query(models.AgeReviewSignal).filter(
        models.AgeReviewSignal.created_at < cutoff)}
    db.query(models.AgeReviewSignal).filter(models.AgeReviewSignal.created_at < cutoff).delete(synchronize_session=False)
    for uid in user_ids:
        refresh_request(db, uid)


def refresh_request(db, uid):
    user = db.get(models.User, uid)
    if user:
        user.age_check_requested = db.query(models.AgeReviewSignal.id).filter_by(
            user_id=uid, status="requested").first() is not None
