"""Durable post translations and a single-flight, local-only publication queue."""
import asyncio
import hashlib
import logging
import threading
from datetime import datetime, timedelta

from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, String, event, inspect, or_, select, update, delete, text as sql_text
from sqlalchemy.orm import Session, aliased

from database import Base, SessionLocal
import models
from services import content_translation as content, translation_provider as provider

log = logging.getLogger(__name__)
TARGETS = ('ru', 'en')
_WAKE = threading.Event()
_STOP = threading.Event()
_THREAD = None


class PostTranslation(Base):
    __tablename__ = 'post_translations'
    key = Column(String(64), primary_key=True)
    post_id = Column(Integer, ForeignKey('posts.id', ondelete='CASCADE'), index=True, nullable=False)
    content_hash = Column(String(64), nullable=False)
    target = Column(String(8), nullable=False)
    source = Column(String(8), default='', nullable=False)
    status = Column(String(16), default='pending', index=True, nullable=False)
    translation = Column(models.EncryptedText, default='', nullable=False)
    requested = Column(Boolean, default=False, nullable=False)
    attempts = Column(Integer, default=0, nullable=False)
    available_at = Column(DateTime, default=datetime.utcnow, index=True, nullable=False)
    claimed_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)


def digest(value):
    return hashlib.sha256((value or '').encode()).hexdigest()


def source_text(post):
    return post.content or post.original_comment or ''


def key_for(post_id, value, target, source=''):
    return digest(f'{post_id}:{digest(value)}:{target}:{source or "auto"}:rich-v1')


def get(db, post_id, value, target, source=''):
    return db.get(PostTranslation, key_for(post_id, value, target, source))


def enqueue(db, post_id, value, target, source='', requested=False, available_at=None):
    if db.bind.dialect.name == 'sqlite':
        from sqlalchemy.dialects.sqlite import insert
    else:
        from sqlalchemy.dialects.postgresql import insert
    now = datetime.utcnow()
    key = key_for(post_id, value, target, source)
    statement = insert(PostTranslation).values(
        key=key, post_id=post_id, content_hash=digest(value), target=target, source=source or '',
        status='pending', translation='', requested=requested, attempts=0,
        available_at=available_at or now, created_at=now,
    )
    db.execute(statement.on_conflict_do_update(index_elements=['key'],
        set_={'available_at': statement.excluded.available_at},
        where=(PostTranslation.status == 'pending') & (PostTranslation.requested == False)))
    return key


def eligible(post, now=None):
    now = now or datetime.utcnow()
    return bool(post and post.is_published and not post.is_draft and not post.is_archived
                and (not post.expires_at or post.expires_at > now)
                and source_text(post).strip())


def _collect(db, flush_context, instances):
    relevant = ('content', 'original_comment', 'is_published', 'is_draft', 'is_archived', 'scheduled_at', 'expires_at')
    posts = set()
    for post in db.new.union(db.dirty):
        if isinstance(post, models.Post) and (post in db.new or any(inspect(post).attrs[field].history.has_changes() for field in relevant)):
            posts.add(post)
    db.info.setdefault('post_translation_changes', set()).update(posts)
    db.info.setdefault('post_translation_deletes', set()).update(post.id for post in db.deleted if isinstance(post, models.Post))


def _enqueue_changes(db, flush_context):
    for post_id in db.info.pop('post_translation_deletes', set()):
        db.execute(delete(PostTranslation).where(PostTranslation.post_id == post_id))
    for post in db.info.pop('post_translation_changes', set()):
        if post in db.deleted or inspect(post).deleted:
            continue
        # Editing the source invalidates every old language; reactions and views do not.
        db.execute(delete(PostTranslation).where(PostTranslation.post_id == post.id, PostTranslation.content_hash != digest(source_text(post))))
        if eligible(post):
            for target in TARGETS:
                enqueue(db, post.id, source_text(post), target, available_at=post.scheduled_at)


def _rollback(db, *args):
    db.info.pop('post_translation_changes', None)
    db.info.pop('post_translation_deletes', None)


def _purge_bulk(execution):
    if not execution.is_delete:
        return
    statement = execution.statement
    table = getattr(statement, 'table', None)
    if table is None or table.name != models.Post.__tablename__:
        return
    ids = select(models.Post.id)
    if statement.whereclause is not None:
        ids = ids.where(statement.whereclause)
    execution.session.execute(delete(PostTranslation).where(PostTranslation.post_id.in_(ids)))


def install_hooks():
    for name, function in [('before_flush', _collect), ('after_flush_postexec', _enqueue_changes),
                           ('after_rollback', _rollback), ('do_orm_execute', _purge_bulk)]:
        if not event.contains(Session, name, function):
            event.listen(Session, name, function)


def run_one():
    """Claim and finish at most one job. No database transaction is held during inference."""
    if not provider.is_local() or not provider.configured():
        return False
    now = datetime.utcnow()
    stale = now - timedelta(minutes=6)
    with SessionLocal() as db:
        # The advisory lock serializes the short claim transaction on PostgreSQL.
        if db.bind.dialect.name == 'postgresql' and not db.execute(sql_text('SELECT pg_try_advisory_xact_lock(73517429)')).scalar():
            return False
        waiting = or_((PostTranslation.status == 'pending') & (PostTranslation.available_at <= now),
                      (PostTranslation.status == 'processing') & (PostTranslation.claimed_at < stale))
        candidate = db.scalar(select(PostTranslation.key).where(waiting).order_by(PostTranslation.available_at, PostTranslation.created_at).limit(1))
        if not candidate:
            return False
        other = aliased(PostTranslation)
        busy = select(other.key).where(other.status == 'processing', other.claimed_at >= stale).exists()
        claimed = db.execute(update(PostTranslation).where(PostTranslation.key == candidate, waiting, ~busy).values(
            status='processing', claimed_at=now, attempts=PostTranslation.attempts + 1))
        db.commit()
        if claimed.rowcount != 1:
            return False
        job = db.get(PostTranslation, candidate)
        post = db.get(models.Post, job.post_id)
        if (not post or digest(source_text(post)) != job.content_hash or
                (not job.requested and not eligible(post)) or (post.expires_at and post.expires_at <= now)):
            db.delete(job)
            db.commit()
            return True
        if post.scheduled_at and post.scheduled_at > now and not job.requested:
            job.status, job.available_at = 'pending', post.scheduled_at
            db.commit()
            return True
        original, user_id, target, post_id = source_text(post), post.user_id, job.target, post.id
        source = job.source or content.detected_language(original)
        if not source or source == target:
            job.status, job.translation = 'same', ''
            db.commit()
            return True
        db.commit()
        try:
            content.reserve(user_id, len(original))
            translated = asyncio.run(provider.translate_one(original, target, source))
        except (content.QuotaExceeded, provider.TranslationError, ValueError, OSError):
            db.expire_all()
            job = db.get(PostTranslation, candidate)
            if job:
                job.status = 'pending'
                job.available_at = datetime.utcnow() + timedelta(seconds=min(1800, 30 * 2 ** min(job.attempts, 6)))
                db.commit()
            return True
        db.expire_all()
        job = db.get(PostTranslation, candidate)
        post = db.get(models.Post, post_id)
        if job and post and digest(source_text(post)) == job.content_hash:
            job.translation, job.status = translated, 'ready'
        elif job:
            db.delete(job)
        db.commit()
    return True


def _work():
    while not _STOP.is_set():
        try:
            worked = run_one()
        except Exception:
            # Never log private text, model output, URLs or credentials.
            log.warning('Post translation queue iteration failed')
            worked = False
        if not worked:
            _WAKE.wait(3)
            _WAKE.clear()


def start():
    global _THREAD
    if _THREAD and _THREAD.is_alive():
        return
    _STOP.clear()
    _THREAD = threading.Thread(target=_work, name='nuvora-post-translations', daemon=True)
    _THREAD.start()


def stop():
    _STOP.set()
    _WAKE.set()
