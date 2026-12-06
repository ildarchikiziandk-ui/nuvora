import importlib.util
import shutil
import sys
import sqlite3
import json
import pytest
from pathlib import Path

from database import engine


@pytest.mark.parametrize('maintenance',[False,True])
def test_scoped_installer_keeps_private_templates_and_checks_authenticated_pages(tmp_path,monkeypatch,maintenance):
    root=Path(__file__).parents[1]
    monkeypatch.syspath_prepend(str(root/'deploy'))
    spec=importlib.util.spec_from_file_location('soft_light_install',root/'deploy/soft_light_update.py')
    package=importlib.util.module_from_spec(spec);spec.loader.exec_module(package)
    app=tmp_path/'app'
    shutil.copytree(root,app,ignore=shutil.ignore_patterns('.git','venv','.venv','.cache','__pycache__','uploads','data','*.db','*.db-*','*.sqlite','*.sqlite-*','*.sqlite3'))
    (app/'venv').symlink_to(Path(sys.executable).parent.parent,target_is_directory=True)
    package.up.db_copy(Path(engine.url.database),app/'quant.db')
    monkeypatch.setattr(package.up,'APP',app)
    with sqlite3.connect(app/'quant.db') as db:
        db.execute("INSERT OR REPLACE INTO v3_site_settings(key,value) VALUES ('maintenance',?)",(json.dumps(maintenance),))
    private=b'private legal clause\nNuvora+\nserver country selector\n'
    assert package.prepare(private,b'upstream','templates/partials/macros.html',package.BASE)==private.replace(b'Nuvora+',b'Nuvora Pro')
    assert all(not x.startswith(('models.py','main.py','deps.py','config.py','templates/register','templates/base')) for x in package.up.FILES)
    folder=tmp_path/'check';folder.mkdir();package.smoke(folder,[])

    assert package.maintenance_settings(app/'quant.db')[0] is maintenance
    assert package.maintenance_settings(folder/'candidate/quant.db')[0] is False


def test_maintenance_check_rejects_unrelated_503(monkeypatch):
    root=Path(__file__).parents[1]
    monkeypatch.syspath_prepend(str(root/'deploy'))
    spec=importlib.util.spec_from_file_location('soft_maintenance_check',root/'deploy/soft_light_update.py')
    package=importlib.util.module_from_spec(spec);spec.loader.exec_module(package)
    class Response:
        status=503
        body=b'<h2>Nuvora</h2><p>A &amp; B</p>'
        def read(self):return self.body
    class Connection:
        def __init__(self,*args,**kwargs):pass
        def request(self,*args,**kwargs):pass
        def getresponse(self):return Response()
        def close(self):pass
    monkeypatch.setattr(package.http.client,'HTTPConnection',Connection)
    package.check_maintenance(8000,'A & B')
    Response.body=b'upstream unavailable'
    with pytest.raises(RuntimeError):package.check_maintenance(8000,'A & B')
