import importlib.util
import shutil
import sys
from pathlib import Path
from database import engine


def test_ai_signup_installer_checks_clone_without_consuming_live_slot(tmp_path,monkeypatch):
    root=Path(__file__).parents[1];monkeypatch.syspath_prepend(str(root/'deploy'))
    spec=importlib.util.spec_from_file_location('ai_install',root/'deploy/ai_signup_update.py')
    package=importlib.util.module_from_spec(spec);spec.loader.exec_module(package)
    app=tmp_path/'app';shutil.copytree(root,app,ignore=shutil.ignore_patterns('.git','venv','.venv','.cache','__pycache__','uploads','data','*.db','*.db-*','*.sqlite','*.sqlite-*','*.sqlite3'))
    (app/'venv').symlink_to(Path(sys.executable).parent.parent,target_is_directory=True)
    package.up.db_copy(Path(engine.url.database),app/'quant.db');monkeypatch.setattr(package.up,'APP',app)
    folder=tmp_path/'check';folder.mkdir();package.smoke(folder,[])
    import sqlite3
    with sqlite3.connect(app/'quant.db') as db:assert db.execute("SELECT COUNT(*) FROM v3_site_settings WHERE key='yayandikbot_enrollment'").fetchone()[0]==0
    with sqlite3.connect(folder/'candidate/quant.db') as db:assert db.execute("SELECT COUNT(*) FROM v3_site_settings WHERE key='yayandikbot_enrollment'").fetchone()[0]==1
    old=b'private server settings\nrouter=APIRouter()\n'
    prepared=package.prepare(old,(root/'routers/age_assurance.py').read_bytes(),'routers/age_assurance.py',package.up.BASE)
    assert prepared.startswith(old) and b'ai_signup_router' in prepared
