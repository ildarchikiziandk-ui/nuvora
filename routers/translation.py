from typing import Literal

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from database import get_db
import models
import auth
from deps import current_user
from services import content_translation as service, translation_provider as provider, ratelimit

router = APIRouter()


class TranslationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: Literal["post", "message", "group_message"]
    object_id: int = Field(gt=0)
    target: Literal["ru", "en", "kk", "be", "de", "fr", "es", "it", "pt", "pl", "nl", "sv", "fi", "da"]
    source: Literal["ru", "en", "kk", "be", "de", "fr", "es", "it", "pt", "pl", "nl", "sv", "fi", "da"] | None = None
    external_consent: bool = False


def error(message, status):
    return JSONResponse({"ok": False, "error": message}, status_code=status, headers={"Cache-Control": "private, no-store"})


@router.post("/translate/content")
async def translate_content(payload: TranslationRequest, request: Request, db: Session = Depends(get_db)):
    user = current_user(request, db)
    if not user:
        return error("Войдите, чтобы переводить текст.", 401)
    if not provider.is_local() and not payload.external_consent:
        return error("Подтвердите отправку выбранного текста переводчику.", 400)
    if not ratelimit.hit(f"translation:{user.id}", 20, 60):
        return error("Слишком много запросов. Попробуйте позже.", 429)
    original = service.readable(db, user, payload.kind, payload.object_id)
    if not original:
        return error("Материал недоступен.", 404)
    text, public = original
    user_id = user.id
    if not text.strip() or len(text) > 15000:
        return error("Для перевода нужен текст длиной до 15 000 символов.", 400)
    if payload.source == payload.target or not service.translation_needed(text, payload.target):
        return JSONResponse({"ok": True, "translation": text, "target": payload.target,
                             "skipped": True, "reason": "same_language"},
                            headers={"Cache-Control": "private, no-store"})
    key = service.revision(payload.kind, payload.object_id, text, payload.target, payload.source)
    cached = service.cache_get(db, key) if public else None
    if cached is not None:
        return JSONResponse({"ok": True, "translation": cached, "translation_html": service.rendered_translation(cached), "target": payload.target, "provider": provider.label(), "cached": True},
                            headers={"Cache-Control": "private, no-store"})
    try:
        if not provider.configured():
            return error("Переводчик ещё не подключён.", 503)
        await run_in_threadpool(service.reserve, user.id, len(text))
        translated = await provider.translate_one(text, payload.target, payload.source or service.detected_language(text))
    except service.QuotaExceeded:
        return error("Дневной лимит перевода исчерпан.", 429)
    except (provider.TranslationError, ValueError, OSError):
        return error("Не удалось выполнить перевод. Попробуйте позже.", 503)
    # За время запроса могли удалить сообщение, исключить из группы или скрыть пост.
    db.expire_all()
    fresh_user = db.query(models.User).filter_by(id=user_id).first()
    if not fresh_user or not auth._resolve_user(request, db):
        return error("Войдите, чтобы переводить текст.", 401)
    current = service.readable(db, fresh_user, payload.kind, payload.object_id)
    if not current or current[0] != text:
        return error("Материал недоступен.", 404)
    if public and current[1]:
        service.cache_put(db, key, translated)
    return JSONResponse({"ok": True, "translation": translated, "translation_html": service.rendered_translation(translated), "target": payload.target, "provider": provider.label(), "cached": False},
                        headers={"Cache-Control": "private, no-store"})


@router.get("/translate/info")
def translation_info():
    return JSONResponse({"local": provider.is_local(), "configured": provider.configured(), "provider": provider.label()},
                        headers={"Cache-Control": "no-store"})
