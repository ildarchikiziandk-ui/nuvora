"""Полная одноразовая сборка kk/be через выбранный переводчик. По умолчанию только план."""
import argparse
import hashlib
import html
import json
import os
from pathlib import Path
import re
import sys
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from services import i18n, translation_provider as provider
from tools.i18n_extract import collect

PROTECTED = re.compile(r"\{\}|\{[^{}\n]+\}|https?://[^\s<>]+|&[A-Za-z0-9#]+;|<[^>]+>|\bNuvora\+?\b")
TOKEN = re.compile(r"NVPH\d{4}TOKEN")


def atomic_json(path, value):
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def protect(source):
    pieces, dynamic = [], 0
    def replace(match):
        nonlocal dynamic
        original = match.group()
        if original == "{}":
            value = "{" + str(dynamic) + "}"
            dynamic += 1
        else:
            value = original
        token = f"NVPH{len(pieces):04d}TOKEN"
        pieces.append((token, value))
        return token
    return PROTECTED.sub(replace, source), pieces


def restore(translated, pieces):
    expected = {token for token, _ in pieces}
    if set(TOKEN.findall(translated)) != expected or any(translated.count(token) != 1 for token in expected):
        raise ValueError("Переводчик изменил служебную вставку. Словарь не опубликован.")
    # Новая разметка из внешнего ответа не может стать HTML/скриптом.
    if "<" in translated or ">" in translated:
        raise ValueError("Неожиданная разметка в переводе.")
    for token, value in pieces:
        translated = translated.replace(token, value)
    return translated.strip()


def plan_keys():
    return sorted(set(collect(include_all=True)) | set(i18n.ui_keys()))


def build_language(lang, keys, directory, apply, max_characters):
    path = directory / f"{lang}.json"
    try:
        have = json.loads(path.read_text())
    except (OSError, ValueError):
        have = {}
    missing = [key for key in keys if not isinstance(have.get(key), str) or not have[key].strip()]
    protected = [(key, *protect(key)) for key in missing]
    characters = sum(len(item[1]) for item in protected)
    print(f"{lang}: фраз {len(keys)}, готово {len(keys) - len(missing)}, осталось {len(missing)}, символов к отправке {characters}")
    if characters > max_characters:
        raise ValueError("Превышен явно заданный предел символов.")
    if not apply:
        return characters
    if missing and not provider.configured():
        raise ValueError("Сначала подключите переводчик на сервере.")
    batch, size = [], 0
    def flush():
        nonlocal batch, size
        if not batch:
            return
        output = provider.translate_batch([item[1] for item in batch], lang)
        ready = {item[0]: restore(result, item[2]) for item, result in zip(batch, output)}
        if any(not value for value in ready.values()):
            raise ValueError("Пустой перевод.")
        have.update(ready)
        atomic_json(path, have)  # успешные пакеты не оплачиваются заново при продолжении
        print(f"{lang}: сохранено {len(have)} фраз", flush=True)
        batch, size = [], 0
    for item in protected:
        if len(item[1]) > (4000 if provider.is_local() else 9000):
            raise ValueError("Слишком длинная фраза; требуется ручное разбиение.")
        if size + len(item[1]) > 9000 or len(batch) >= (1 if provider.is_local() else 40):
            flush()
        batch.append(item)
        size += len(item[1])
    flush()
    if not set(keys) <= have.keys():
        raise ValueError("Словарь неполный.")
    return characters


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true", help="Запустить сборку статических надписей выбранным переводчиком")
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--max-characters", type=int, default=500000, help="Суммарный предел для двух языков за этот запуск")
    args = parser.parse_args()
    keys = plan_keys()
    directory = ROOT / "i18n"
    if args.check:
        for lang in ("kk", "be"):
            print(lang, "готов" if i18n.is_ready(lang) else "нужна полная сборка")
        return 0 if all(i18n.is_ready(lang) for lang in ("kk", "be")) else 1
    # Проверяем бюджет обоих языков до первого оплачиваемого запроса.
    total = sum(build_language(lang, keys, directory, False, args.max_characters) for lang in ("kk", "be"))
    if total > args.max_characters:
        raise ValueError("Суммарный план превышает предел. Запросов не было.")
    if not args.apply:
        print("План без API-запросов. Для выполнения добавьте --apply и осознанный --max-characters.")
        return 0
    for lang in ("kk", "be"):
        build_language(lang, keys, directory, True, args.max_characters)
    atomic_json(directory / "keys.json", keys)
    for lang in ("kk", "be"):
        atomic_json(directory / f"{lang}.meta.json", {
            "complete": True, "keys_sha256": i18n.keys_digest(keys),
            "provider": provider.label(), "generated_at": datetime.now(timezone.utc).isoformat(),
            "phrase_count": len(keys), "reviewed_by_native_speaker": False,
        })
    print("Оба словаря собраны полностью. Перезапустите сайт. Нужна вычитка носителем языка.")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (ValueError, provider.TranslationError) as error:
        # В ошибке провайдера есть только безопасный код, без ключа и отправленного текста.
        print(str(error), file=sys.stderr)
        raise SystemExit(1)
