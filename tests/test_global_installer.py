import ast,difflib,types
from pathlib import Path
import pytest
source=ast.parse((Path(__file__).resolve().parents[1]/'deploy/global_update.py').read_text())
node=next(n for n in source.body if isinstance(n,ast.FunctionDef) and n.name=='contextual')
namespace={'difflib':difflib};exec(compile(ast.Module(body=[node],type_ignores=[]),'contextual','exec'),namespace)
installer=types.SimpleNamespace(contextual=namespace['contextual'])

def test_nearby_private_changes_are_preserved():
    base=b'first\nprivate=old\nshared\npublic=old\nlast\n'
    current=base.replace(b'private=old',b'private=server')
    target=base.replace(b'public=old',b'public=new')
    assert installer.contextual(current,base,target,'test')==current.replace(b'public=old',b'public=new')

def test_overlapping_private_change_is_not_overwritten():
    base=b'first\nvalue=old\nlast\n'
    with pytest.raises(RuntimeError):installer.contextual(base.replace(b'old',b'server'),base,base.replace(b'old',b'new'),'test')


def test_first_service_install_does_not_stop_nonexistent_unit(tmp_path,monkeypatch):
    import importlib.util
    spec=importlib.util.spec_from_file_location('global_services',Path(__file__).resolve().parents[1]/'deploy/prepare_global_services.py')
    services=importlib.util.module_from_spec(spec);spec.loader.exec_module(services)
    calls=[]
    def run(*args,**kwargs):
        calls.append(tuple(args[0]))
        return types.SimpleNamespace(returncode=3 if 'is-active' in args[0] else 0)
    monkeypatch.setattr(services.subprocess,'run',run)
    services.switch('new-service',tmp_path/'new.service',b'[Service]\n',lambda:calls.append(('probe',)))
    assert ('systemctl','stop','new-service') not in calls
    assert ('systemctl','start','new-service') in calls
    assert calls.index(('probe',))<calls.index(('systemctl','enable','new-service'))


def test_failed_service_probe_restores_existing_configuration(tmp_path,monkeypatch):
    import importlib.util
    spec=importlib.util.spec_from_file_location('global_services_rollback',Path(__file__).resolve().parents[1]/'deploy/prepare_global_services.py')
    services=importlib.util.module_from_spec(spec);spec.loader.exec_module(services)
    calls=[]
    monkeypatch.setattr(services.os,'chown',lambda *args:None)  # root-only metadata operation is simulated here.
    monkeypatch.setattr(services.subprocess,'run',lambda args,**kw:calls.append(tuple(args)) or types.SimpleNamespace(returncode=0))
    path=tmp_path/'old.service';path.write_bytes(b'old working service')
    def fail():raise RuntimeError('Model failed')
    with pytest.raises(RuntimeError):services.switch('old',path,b'new service',fail)
    assert path.read_bytes()==b'old working service'
    assert calls[-1]==('systemctl','start','old')
