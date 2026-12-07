"""Перевод только выбранного доступного объекта. Бюджет резервируется до HTTP."""
import hashlib
import re
import threading
from functools import lru_cache
from datetime import datetime, timedelta

from sqlalchemy import update
from database import SessionLocal
import models
from services import social, translation_provider as provider


# One classifier per worker; no text is stored in a detection cache.
_DETECTION_LOCK = threading.Lock()


@lru_cache(maxsize=1)
def _identifier():
    from langid.langid import LanguageIdentifier, model
    identifier = LanguageIdentifier.from_modelstring(model, norm_probs=True)
    identifier.set_languages(["ru", "en", "kk", "be", "de", "fr", "es", "it", "pt", "pl", "nl", "sv", "fi", "da"])
    return identifier


def detected_language(text):
    cleaned = re.sub(r"https?://\S+|@[\w.]+", " ", text or "")
    # Very short greetings lack enough evidence for statistical identification.
    if " ".join(re.findall(r"[а-яё]+", cleaned.lower())) in {"как дела", "как ты", "норм", "ага", "угу", "да", "нет", "окей"} and not re.search(r"[a-zA-ZіІўЎәӘғҒқҚңҢөӨұҰүҮһҺ]", cleaned):
        return "ru"
    if not any(char.isalpha() for char in cleaned):
        return None
    with _DETECTION_LOCK:
        return _identifier().classify(cleaned)[0]


def translation_needed(text, target=None):
    from services import i18n
    language = detected_language(text)
    return bool(language and language != (target or i18n.current()))


class QuotaExceeded(Exception):
    pass


def readable(db, user, kind, object_id):
    """Админские права не дают читать чужую личную переписку."""
    if kind == "post":
        obj = db.get(models.Post, object_id)
        if not social.can_view_post(db, user, obj):
            return None
        return obj.content or obj.original_comment or "", bool(social.can_view_post(db, None, obj))
    if kind == "message":
        from routers.messages import visible_to, special_kind
        obj = db.get(models.Message, object_id)
        if not visible_to(obj, user.id) or special_kind(obj.content or ""):
            return None
        # Исчезающие сообщения не отправляются внешнему провайдеру.
        if obj.disappear_at or obj.content_encrypted:
            return None
        return obj.content or "", False
    if kind == "group_message":
        obj = db.get(models.GroupMessage, object_id)
        if not obj or obj.is_deleted or (obj.content or "").startswith("[[v3:"):
            return None
        group = db.get(models.GroupChat, obj.group_id)
        member = db.query(models.GroupMember.id).filter_by(group_id=obj.group_id, user_id=user.id).first()
        if not group or not member:
            return None
        return obj.content or "", False
    return None


def revision(kind, object_id, text, target, source=None):
    engine = provider.settings().get("model_version","local-m2m100-int8-v1") if provider.is_local() else "yandex-v2"
    return hashlib.sha256(f"{kind}:{object_id}:{target}:{source or 'auto'}:{engine}:rich-v1:{text}".encode()).hexdigest()


def reserve(user_id, amount):
    """Два условных UPDATE в одной транзакции: параллельные запросы не обходят лимит."""
    cfg = provider.settings()
    day = datetime.utcnow().strftime("%Y-%m-%d")
    with SessionLocal() as db:
        dialect = db.bind.dialect.name
        if dialect == "sqlite":
            from sqlalchemy.dialects.sqlite import insert
        elif dialect == "postgresql":
            from sqlalchemy.dialects.postgresql import insert
        else:
            raise QuotaExceeded()
        with db.begin():
            for scope, cap in (("global", cfg["global_daily"]), (f"user:{user_id}", cfg["user_daily"])):
                db.execute(insert(models.TranslationQuota).values(day=day, scope=scope, characters=0).on_conflict_do_nothing(index_elements=["day", "scope"]))
                changed = db.execute(update(models.TranslationQuota).where(
                    models.TranslationQuota.day == day, models.TranslationQuota.scope == scope,
                    models.TranslationQuota.characters + amount <= cap
                ).values(characters=models.TranslationQuota.characters + amount))
                if changed.rowcount != 1:
                    raise QuotaExceeded()
            # Журнал содержит только счётчики, не тексты или ID сообщений.
            db.query(models.TranslationQuota).filter(models.TranslationQuota.day < (
                datetime.utcnow() - timedelta(days=40)).strftime("%Y-%m-%d")).delete(synchronize_session=False)


def cache_get(db, key):
    row = db.get(models.ContentTranslationCache, key)
    return row.translation if row and row.expires_at > datetime.utcnow() else None


def cache_put(db, key, translation):
    if db.bind.dialect.name == "sqlite":
        from sqlalchemy.dialects.sqlite import insert
    else:
        from sqlalchemy.dialects.postgresql import insert
    values = dict(key=key, translation=translation, expires_at=datetime.utcnow() + timedelta(hours=24))
    db.execute(insert(models.ContentTranslationCache).values(**values).on_conflict_do_update(index_elements=["key"], set_=values))
    db.query(models.ContentTranslationCache).filter(models.ContentTranslationCache.expires_at <= datetime.utcnow()).delete(synchronize_session=False)
    db.commit()


def purge_cache(db):
    db.query(models.ContentTranslationCache).filter(models.ContentTranslationCache.expires_at <= datetime.utcnow()).delete(synchronize_session=False)
    db.query(models.TranslationQuota).filter(models.TranslationQuota.day < (
        datetime.utcnow() - timedelta(days=40)).strftime("%Y-%m-%d")).delete(synchronize_session=False)


def rendered_translation(value):
    """Use the same escaped formatting as posts, never trust provider HTML."""
    from services import text, i18n
    from html import escape
    rendered = str(text.richtext(value))
    hint = escape(i18n.phrase("Спойлер — нажмите, чтобы открыть"), quote=True)
    return rendered.replace('title="Спойлер — нажмите, чтобы открыть"', 'title="' + hint + '"')
