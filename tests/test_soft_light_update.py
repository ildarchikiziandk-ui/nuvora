import importlib.util
import shutil
import sys
from pathlib import Path

from database import engine


def test_scoped_installer_keeps_private_templates_and_checks_authenticated_pages(tmp_path,monkeypatch):
    root=Path(__file__).parents[1]
    monkeypatch.syspath_prepend(str(root/'deploy'))
    spec=importlib.util.spec_from_file_location('soft_light_install',root/'deploy/soft_light_update.py')
    package=importlib.util.module_from_spec(spec);spec.loader.exec_module(package)
    app=tmp_path/'app'
    shutil.copytree(root,app,ignore=shutil.ignore_patterns('.git','venv','.venv','.cache','__pycache__','uploads','data','*.db','*.db-*','*.sqlite','*.sqlite-*','*.sqlite3'))
    (app/'venv').symlink_to(Path(sys.executable).parent.parent,target_is_directory=True)
    package.up.db_copy(Path(engine.url.database),app/'quant.db')
    monkeypatch.setattr(package.up,'APP',app)
    private=b'private legal clause\nNuvora+\nserver country selector\n'
    assert package.prepare(private,b'upstream','templates/partials/macros.html',package.BASE)==private.replace(b'Nuvora+',b'Nuvora Pro')
    assert all(not x.startswith(('models.py','main.py','deps.py','config.py','templates/register','templates/base')) for x in package.up.FILES)
    folder=tmp_path/'check';folder.mkdir();package.smoke(folder,[])
