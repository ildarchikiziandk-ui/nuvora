import base64
import hashlib
import io
from functools import lru_cache

from cryptography.fernet import Fernet
from PIL import Image, ImageOps

import config
from .security import allowed

MAX_FILE = 8 * 1024 * 1024


@lru_cache(maxsize=1)
def file_cipher():
    key = config.env("LANKA_FILE_KEY")
    if key:
        return Fernet(key.encode())
    material = hashlib.pbkdf2_hmac("sha256", config.SECRET_KEY.encode(), b"nuvora-lanka-private-files", 310_000)
    return Fernet(base64.urlsafe_b64encode(material))


async def convert(upload, kind):
    raw = await upload.read(MAX_FILE + 1)
    if not raw or len(raw) > MAX_FILE:
        raise ValueError("Допустимый размер файла — до 8 МБ.")
    if raw.startswith(b"%PDF-") and kind != "photo":
        return file_cipher().encrypt(raw), "application/pdf"
    try:
        with Image.open(io.BytesIO(raw), formats=("JPEG", "PNG", "WEBP")) as img:
            width, height = img.size
            if width * height > 36_000_000:
                raise ValueError("Изображение слишком большое.")
            img = ImageOps.exif_transpose(img)
            img.thumbnail((2000, 2000))
            out = io.BytesIO()
            clean = Image.new("RGB", img.size)
            clean.paste(img.convert("RGB"))
            clean.save(out, "WEBP", quality=86)
    except (OSError, Image.DecompressionBombError) as exc:
        raise ValueError("Поддерживаются JPEG, PNG и WebP, для документов также PDF.") from exc
    return file_cipher().encrypt(out.getvalue()), "image/webp"


def may_read(member, item):
    if member.role == "admin":
        return True
    if item.kind == "photo":
        return allowed(member, "gallery") and (item.album != "Личный" or item.member_id == member.id)
    section = "budget" if item.kind == "receipt" else "documents"
    return allowed(member, section) and (item.member_id == member.id or (item.family_id and item.family_id == member.family_id))
