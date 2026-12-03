"""Create and verify an online SQLite backup before upgrading Nuvora."""
import argparse
import datetime
import os
from pathlib import Path
import sqlite3
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from sqlalchemy.engine import make_url

import config


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--destination", type=Path, default=Path("/opt/nuvora-backups"))
    arguments = parser.parse_args()
    os.umask(0o077)
    settings = make_url(config.DATABASE_URL)
    if settings.get_backend_name() != "sqlite" or not settings.database or settings.database == ":memory:":
        raise SystemExit("Для этой базы нужен проверенный дамп средствами её сервера.")
    source = (ROOT / settings.database).resolve(strict=True)
    backup_dir = arguments.destination
    backup_dir.mkdir(mode=0o700, exist_ok=True)
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    temporary = Path(tempfile.mkdtemp(prefix=f"lanka-{stamp}-", dir=backup_dir))
    try:
        with sqlite3.connect(source.as_uri() + "?mode=ro", uri=True) as db, sqlite3.connect(temporary / "nuvora.db") as snapshot:
            db.backup(snapshot)
            if snapshot.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
                raise RuntimeError("Резервная база не прошла проверку целостности.")
        if (ROOT / ".env").is_file():
            (temporary / "nuvora.env").write_bytes((ROOT / ".env").read_bytes())
        print(temporary)
    except Exception:
        for path in temporary.iterdir():
            path.unlink()
        temporary.rmdir()
        raise


if __name__ == "__main__":
    main()
