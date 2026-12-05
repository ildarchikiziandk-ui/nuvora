"""Registration enhancements preserve private server templates and work without v4."""
import importlib.util
import shutil
import sys
from pathlib import Path

from database import engine


def test_forms_install_keeps_private_country_and_works_without_v4(tmp_path,monkeypatch):
    root=Path(__file__).parents[1]
    monkeypatch.syspath_prepend(str(root/'deploy'))
    spec=importlib.util.spec_from_file_location('forms_install',root/'deploy/forms_update.py')
    package=importlib.util.module_from_spec(spec);spec.loader.exec_module(package)
    app=tmp_path/'app'
    shutil.copytree(root,app,ignore=shutil.ignore_patterns('.git','venv','.venv','.cache','__pycache__','uploads','data','*.db','*.db-*','*.sqlite','*.sqlite-*','*.sqlite3'))
    (app/'venv').symlink_to(Path(sys.executable).parent.parent,target_is_directory=True)
    shutil.rmtree(app/'packs/v4')
    template=app/'templates/register.html'
    private=template.read_text().replace('<form method="post" action="/register">',
        '<form method="post" action="/register"><label class="field"><span>Страна проживания</span><select name="country" required><option value="">Выберите страну</option><option value="RU">Россия</option><option value="KZ">Казахстан</option></select></label>')
    template.write_text(private)
    assert all(not path.startswith(('templates/','routers/','models')) for path in package.up.FILES)
    package.up.db_copy(Path(engine.url.database),app/'quant.db')
    monkeypatch.setattr(package.up,'APP',app)
    folder=tmp_path/'check';folder.mkdir()
    package.smoke(folder,[])
    assert template.read_text()==private
    assert 'name="country"' in (folder/'candidate/templates/register.html').read_text()
