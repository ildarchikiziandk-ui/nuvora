import importlib.util,shutil,sys
from pathlib import Path
from database import engine


def test_tools_installer_creates_real_files_only_in_clone(tmp_path,monkeypatch):
    root=Path(__file__).parents[1];monkeypatch.syspath_prepend(str(root/'deploy'))
    spec=importlib.util.spec_from_file_location('nuva_install',root/'deploy/nuva_tools_update.py');package=importlib.util.module_from_spec(spec);spec.loader.exec_module(package)
    app=tmp_path/'app';shutil.copytree(root,app,ignore=shutil.ignore_patterns('.git','venv','.venv','.cache','__pycache__','uploads','data','*.db','*.db-*','*.sqlite','*.sqlite-*','*.sqlite3'))
    (app/'venv').symlink_to(Path(sys.executable).parent.parent,target_is_directory=True)
    package.up.db_copy(Path(engine.url.database),app/'quant.db');monkeypatch.setattr(package.up,'APP',app)
    folder=tmp_path/'check';folder.mkdir();package.smoke(folder,[])
    import sqlite3
    with sqlite3.connect(app/'quant.db') as db:assert db.execute('SELECT COUNT(*) FROM nuva_artifacts').fetchone()[0]==0
    with sqlite3.connect(folder/'candidate/quant.db') as db:assert db.execute('SELECT COUNT(*) FROM nuva_artifacts').fetchone()[0]==3
