"""Exercise the installer against an isolated app and SQLite, never system services."""
import importlib.util
import shutil
import sys
from pathlib import Path

from database import engine

spec=importlib.util.spec_from_file_location('experience_update',Path(__file__).parents[1]/'deploy/v4_experience.py')
up=importlib.util.module_from_spec(spec);spec.loader.exec_module(up)


def test_clone_smoke_renders_authenticated_new_feature(tmp_path,monkeypatch):
    root=Path(__file__).parents[1]
    app=tmp_path/'app'
    shutil.copytree(root,app,ignore=shutil.ignore_patterns('.git','venv','.venv','.cache','__pycache__','uploads','data','*.db','*.db-*','*.sqlite','*.sqlite-*','*.sqlite3'))
    (app/'venv').symlink_to(Path(sys.executable).parent.parent,target_is_directory=True)
    up.db_copy(Path(engine.url.database),app/'quant.db')
    monkeypatch.setattr(up,'APP',app)
    backup=tmp_path/'smoke';backup.mkdir()
    up.smoke(backup,[])
    assert (backup/'runtime-check.log').exists()
    # Synthetic account belongs only to clone, not to the app's original DB.
    import sqlite3
    with sqlite3.connect(app/'quant.db') as db:
        assert db.execute('SELECT COUNT(*) FROM users WHERE username LIKE "smoke_%"').fetchone()[0]==0
    with sqlite3.connect(backup/'candidate/quant.db') as db:
        assert db.execute('SELECT COUNT(*) FROM users WHERE username LIKE "smoke_%"').fetchone()[0]==1
