"""Локальный M2M100 или явно настроенный Yandex. Автопереключения наружу нет."""
import json
import os
import re
from pathlib import Path

import httpx

ENDPOINT = "https://translate.api.cloud.yandex.net/translate/v2/translate"
TARGETS = {"ru", "en", "kk", "be", "de", "fr", "es", "it", "pt", "pl", "nl", "sv", "fi", "da"}


class TranslationError(Exception):
    pass


def settings():
    path = Path(os.environ.get("NUVORA_TRANSLATOR_CONFIG", "/etc/nuvora-translator.json"))
    try:
        data = json.loads(path.read_text())
        if not isinstance(data, dict):
            data = {}
    except (OSError, ValueError):
        data = {}
    return {
        "model_version": data.get("model_version","local-m2m100-int8-v1"),
        "provider": data.get("provider", "yandex"),
        "local_token": data.get("local_token", ""),
        "api_key": os.environ.get("YANDEX_TRANSLATE_API_KEY") or data.get("api_key", ""),
        "folder_id": os.environ.get("YANDEX_TRANSLATE_FOLDER_ID") or data.get("folder_id", ""),
        "global_daily": max(0, min(1000000, int(data.get("global_daily", 10000)))),
        "user_daily": max(0, min(100000, int(data.get("user_daily", 3000)))),
    }


def payload(texts, target, source=None):
    if target not in TARGETS or not texts or sum(map(len, texts)) > 15000:
        raise TranslationError("invalid_input")
    result = {"targetLanguageCode": target, "format": "PLAIN_TEXT", "texts": texts}
    if source:
        result["sourceLanguageCode"] = source
    folder = settings()["folder_id"]
    if folder:
        result["folderId"] = folder
    return result


def is_local():
    return settings().get("provider") == "local"


def configured():
    cfg = settings()
    return bool(cfg.get("local_token") if is_local() else cfg.get("api_key"))


def label():
    return "Локальный переводчик Nuvora" if is_local() else "Yandex Translate"


def endpoint():
    # Адрес локальной службы фиксирован: файл настроек не открывает произвольный URL.
    return "http://127.0.0.1:8092/translate" if is_local() else ENDPOINT


def headers():
    cfg = settings()
    key = cfg.get("local_token") if is_local() else cfg.get("api_key")
    if not isinstance(key, str) or not key.strip():
        raise TranslationError("not_configured")
    scheme = "Bearer " if is_local() else "Api-Key "
    return {"Authorization": scheme + key.strip(), "Content-Type": "application/json"}


def decode(raw, count):
    try:
        result = json.loads(raw)
        values = result["translations"]
        if len(values) != count:
            raise ValueError()
        texts = [item["text"] for item in values]
        if any(not isinstance(t, str) or not t.strip() or len(t) > 40000 for t in texts):
            raise ValueError()
        return texts
    except (ValueError, KeyError, TypeError):
        raise TranslationError("invalid_response") from None


# Protect Nuvora's formatting and literal spans before machine translation.
_RICH_TOKENS = re.compile(r"`[^`\n]{1,300}`|https?://[^\s<>]+|(?<!\w)@[A-Za-z0-9_]{3,30}|\*\*|__|~~|\|\|")


def protect_formatting(text):
    slots = {}
    def replace(match):
        index = len(slots)
        token = f"NVPH{index:04d}TOKEN"
        while token in text or token in slots:
            index += 1
            token = f"NVPH{index:04d}TOKEN"
        slots[token] = match.group()
        return token
    return _RICH_TOKENS.sub(replace, text), slots


def restore_formatting(text, slots):
    for token in slots:
        if text.count(token) != 1:
            raise TranslationError("formatting_not_preserved")
    return re.sub(r"NVPH\d{4}TOKEN", lambda m: slots.get(m.group(), m.group()), text)


async def translate_one(text, target, source=None):
    # Не поддерживаем произвольные URL, прокси окружения, редиректы и повторы.
    try:
        protected, slots = protect_formatting(text)
        body, auth = payload([protected], target, source), headers()
        async with httpx.AsyncClient(timeout=httpx.Timeout(190 if is_local() else 15, connect=3), trust_env=False, follow_redirects=False) as client:
            async with client.stream("POST", endpoint(), json=body, headers=auth) as response:
                response.raise_for_status()
                chunks, size = [], 0
                async for chunk in response.aiter_bytes():
                    size += len(chunk)
                    if size > 131072:
                        raise TranslationError("invalid_response")
                    chunks.append(chunk)
        return restore_formatting(decode(b"".join(chunks), 1)[0], slots)
    except httpx.HTTPError:
        # Ни ключ, ни текст, ни тело ошибки провайдера не попадают в журнал.
        raise TranslationError("provider_unavailable") from None


def translate_batch(texts, target, source="ru"):
    """Только CLI-сборка статического интерфейса, не запросы посетителей."""
    try:
        body, auth = payload(texts, target, source), headers()
        with httpx.Client(timeout=httpx.Timeout(190 if is_local() else 30, connect=5), trust_env=False, follow_redirects=False) as client:
            with client.stream("POST", endpoint(), json=body, headers=auth) as response:
                response.raise_for_status()
                chunks, size = [], 0
                for chunk in response.iter_bytes():
                    size += len(chunk)
                    if size > 1048576:
                        raise TranslationError("invalid_response")
                    chunks.append(chunk)
        return decode(b"".join(chunks), len(texts))
    except httpx.HTTPError:
        raise TranslationError("provider_unavailable") from None
