"""Изолированный CPU-переводчик; запуск только на loopback, без журналирования текстов."""
import hmac
import json
import os
from pathlib import Path
import re
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

LANGUAGES = {"ru", "en", "kk", "be", "de", "fr", "es", "it", "pt", "pl", "nl", "sv", "fi", "da"}
# Служебные вставки сборщика словарей, ссылки и переносы не переводятся.
PROTECTED = re.compile(r"NVPH\d{4}TOKEN|https?://[^\s<>]+|\n+")


class Engine:
    def __init__(self, root):
        os.environ["USE_TORCH"] = "0"
        os.environ["USE_TF"] = "0"
        os.environ["HF_HUB_OFFLINE"] = "1"
        import ctranslate2
        metadata=root/'engine.json'
        self.architecture=json.loads(metadata.read_text()).get('architecture','m2m100') if metadata.exists() else 'm2m100'
        from transformers import M2M100Tokenizer,AutoTokenizer
        from langid.langid import LanguageIdentifier, model
        self.tokenizer = (AutoTokenizer if self.architecture=='madlad400' else M2M100Tokenizer).from_pretrained(str(root / 'source'),local_files_only=True)
        self.translator = ctranslate2.Translator(str(root / "model"), device="cpu", compute_type="int8", inter_threads=1, intra_threads=2)
        self.identifier = LanguageIdentifier.from_modelstring(model, norm_probs=True)
        self.identifier.set_languages(sorted(LANGUAGES))

    def chunk(self, text):
        # Рекурсивно делим исходный текст, а не обрезаем токены.
        if len(self.tokenizer.encode(text)) <= 192:
            return [text]
        middle = len(text) // 2
        cuts = [m.end() for m in re.finditer(r"\s+", text) if 0 < m.end() < len(text)]
        cut = min(cuts, key=lambda n: abs(n - middle)) if cuts else middle
        if not cut:
            raise ValueError("invalid_input")
        return self.chunk(text[:cut]) + self.chunk(text[cut:])

    def phrase(self, text, target, deadline):
        if time.monotonic() > deadline:
            raise ValueError("translation_timeout")
        if not text.strip() or not any(c.isalpha() for c in text):
            return text
        lead = text[:len(text) - len(text.lstrip())]
        tail = text[len(text.rstrip()):]
        prompt='<2'+target+'> '+text.strip() if self.architecture=='madlad400' else text.strip()
        tokens=self.tokenizer.convert_ids_to_tokens(self.tokenizer.encode(prompt))
        kwargs={} if self.architecture=='madlad400' else {'target_prefix':[[self.tokenizer.lang_code_to_token[target]]]}
        result=self.translator.translate_batch([tokens],beam_size=1,max_input_length=0,max_decoding_length=512,**kwargs)[0].hypotheses[0]
        if len(result)>=512:raise ValueError('output_too_long')
        output=self.tokenizer.decode(self.tokenizer.convert_tokens_to_ids(result if self.architecture=='madlad400' else result[1:]),skip_special_tokens=True).strip()
        if not output:
            raise ValueError("empty_translation")
        return lead + output + tail

    def translate(self, text, target, source=None, deadline=None):
        source = source or (self.identifier.classify(text)[0] if getattr(self,'architecture','m2m100')!='madlad400' else None)
        if source == target:
            return text
        if getattr(self,'architecture','m2m100')!='madlad400':self.tokenizer.src_lang=source
        output, offset = [], 0
        for match in PROTECTED.finditer(text):
            output.extend(self.phrase(part, target, deadline) for part in self.chunk(text[offset:match.start()]))
            output.append(match.group())
            offset = match.end()
        output.extend(self.phrase(part, target, deadline) for part in self.chunk(text[offset:]))
        return "".join(output)


def handler(engine, token):
    lock = threading.Lock()
    class Handler(BaseHTTPRequestHandler):
        def setup(self):
            super().setup()
            self.connection.settimeout(10)

        def log_message(self, *args):
            pass

        def reply(self, status, body):
            raw = json.dumps(body, ensure_ascii=False).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(raw)

        def do_GET(self):
            if self.path != "/health":
                return self.reply(404, {"error": "not_found"})
            self.reply(200, {"ok": True, "provider": "local-translation-int8"})

        def do_POST(self):
            if self.path != "/translate":
                return self.reply(404, {"error": "not_found"})
            if not hmac.compare_digest(self.headers.get("Authorization", ""), "Bearer " + token):
                return self.reply(401, {"error": "unauthorized"})
            try:
                size = int(self.headers.get("Content-Length", "0"))
                if not 0 < size <= 65536:
                    raise ValueError()
                data = json.loads(self.rfile.read(size))
                texts = data["texts"]
                target, source = data["targetLanguageCode"], data.get("sourceLanguageCode")
                if target not in LANGUAGES or (source is not None and source not in LANGUAGES):
                    raise ValueError()
                if not isinstance(texts, list) or not 1 <= len(texts) <= 40:
                    raise ValueError()
                if any(not isinstance(t, str) or not t.strip() or len(t) > 15000 for t in texts) or sum(map(len, texts)) > 15000:
                    raise ValueError()
            except (KeyError, TypeError, ValueError):
                return self.reply(400, {"error": "invalid_input"})
            if not lock.acquire(blocking=False):
                return self.reply(503, {"error": "busy"})
            try:
                deadline = time.monotonic() + 180
                result = [{"text": engine.translate(t, target, source, deadline)} for t in texts]
                self.reply(200, {"translations": result})
            except Exception:
                # Не выдаём/не записываем текст запроса, секрет или исключения библиотек.
                self.reply(503, {"error": "translation_failed"})
            finally:
                lock.release()
    return Handler


if __name__ == "__main__":
    root = Path(__file__).resolve().parent
    token = Path(os.environ.get('TRANSLATOR_TOKEN_FILE',str(root/'token'))).read_text().strip()
    if len(token) < 32:
        raise SystemExit("Missing service token")
    engine = Engine(root)
    server = ThreadingHTTPServer(("127.0.0.1", int(os.environ.get('TRANSLATOR_PORT','8092'))), handler(engine, token))
    server.daemon_threads = True
    server.serve_forever()
