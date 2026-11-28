"""Запускается владельцем на сервере; ключ вводится скрыто и не попадает в .env/git."""
import getpass
import grp
import json
import os
from pathlib import Path
import tempfile

def main():
    if os.geteuid() != 0:
        raise SystemExit("Выполните от root на сервере сайта.")
    target = Path("/etc/nuvora-translator.json")
    if target.exists():
        raise SystemExit("Настройки уже существуют. Для изменения сначала сохраните их резервную копию.")
    key = getpass.getpass("API-ключ сервисного аккаунта Yandex Translate (ввод скрыт): ").strip()
    if not key or any(ch.isspace() for ch in key):
        raise SystemExit("Некорректный ключ.")
    group = grp.getgrnam("nuvora").gr_gid
    fd, filename = tempfile.mkstemp(prefix="nuvora-translator-", dir="/etc")
    try:
        with os.fdopen(fd, "w") as file:
            json.dump({"api_key": key, "folder_id": "", "global_daily": 10000, "user_daily": 3000}, file)
        os.chown(filename, 0, group)
        os.chmod(filename, 0o640)
        os.link(filename, target)  # не перезаписывает существующие настройки
    finally:
        os.unlink(filename)
    print("Ключ сохранён. API-запросов и списаний не было.")

if __name__ == "__main__":
    main()
