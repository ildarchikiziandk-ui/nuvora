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


def published_file(revision,name):
    # Fixed public release fixtures work even in CI's shallow checkout.
    if name == 'services/feed.py':
        return (Path(__file__).parent/'fixtures/v4_deploy'/f'{revision[:7]}-feed.py.txt').read_bytes()
    if name in up.SIGNATURES:
        return f'{revision}:{name}'.encode()
    return None


def test_first_package_is_not_confused_with_older_base(tmp_path,monkeypatch):
    source=published_file
    previous=up.KNOWN_RELEASES[1]
    for name in up.SIGNATURES:
        path=tmp_path/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(source(previous,name))
    monkeypatch.setattr(up,'APP',tmp_path)
    monkeypatch.setattr(up,'revision_file',source)
    assert up.installed_base()==previous
    name='services/feed.py'
    current=source(previous,name);target=source(up.KNOWN_RELEASES[0],name)
    import pytest
    # This is the exact false conflict reported by the production installer.
    with pytest.raises(RuntimeError):up.merge(current,source(up.BASE,name),target,name)
    assert up.prepare(current,target,name,up.installed_base())==target


def test_private_edits_after_first_package_survive(monkeypatch):
    source=published_file
    monkeypatch.setattr(up,'revision_file',source)
    name='services/feed.py';previous=up.KNOWN_RELEASES[1]
    current=b'# private server note\n'+source(previous,name)
    target=source(up.KNOWN_RELEASES[0],name)
    actual=up.prepare(current,target,name,previous)
    assert actual==b'# private server note\n'+target


def test_real_conflicts_and_unrecognised_files_are_not_overwritten(monkeypatch):
    import pytest
    monkeypatch.setattr(up,'revision_file',lambda revision,name:b'shared line\n')
    with pytest.raises(RuntimeError,match='пересекающиеся'):
        up.prepare(b'private line\n',b'release line\n','services/feed.py',up.BASE)
    monkeypatch.setattr(up,'revision_file',lambda revision,name:None)
    with pytest.raises(RuntimeError,match='другими правками'):
        up.prepare(b'private new file\n',b'release new file\n','packs/v4/custom.py',up.BASE)


def test_old_install_and_already_updated_files_are_supported(tmp_path,monkeypatch):
    monkeypatch.setattr(up,'APP',tmp_path)
    monkeypatch.setattr(up,'revision_file',lambda revision,name:None)
    assert up.installed_base()==up.BASE
    assert up.prepare(None,b'new module\n','packs/v4/new.py',up.BASE)==b'new module\n'
    assert up.prepare(b'already updated\n',b'already updated\n','services/feed.py',up.BASE)==b'already updated\n'


def test_exact_reported_event_script_is_reconciled_without_losing_fixes(monkeypatch):
    root=Path(__file__).parents[1]
    current=(root/'tests/fixtures/v4_deploy/events-server-6598417.js.txt').read_bytes()
    target=(root/'static/packs/v3/events.js').read_bytes()
    assert b'st.snow_user' in target and b'st.snow_tag' in target
    assert b"if (f.classList.contains('caught')) return;" in target
    assert 'Нет связи'.encode() in target and b'if (!x)' in target
    assert b'st.fireworks' in target and b'if (!moving())' in target
    monkeypatch.setattr(up,'revision_file',lambda revision,name:b'unrelated base\n')
    assert up.prepare(current,target,'static/packs/v3/events.js',up.BASE)==target
    import pytest
    with pytest.raises(RuntimeError):
        up.prepare(current+b'\n// Additional unknown private change\n',target,'static/packs/v3/events.js',up.BASE)
