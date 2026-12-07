import json
import subprocess

import pytest

from deploy import english_update


OLD = """SKIP_TEMPLATES = ()
def skip_template(name, lang=None):
    return False if lang in ("kk", "be") else name.startswith(SKIP_TEMPLATES)
MARKER = 1
"""
PARTIAL = """SKIP_TEMPLATES = ()
def skip_template(name, lang=None):
    if name == "partials/next_chapter.html":
        return True  # This bilingual announcement has its own EN/RU control.
    return False if lang in ("kk", "be") else name.startswith(SKIP_TEMPLATES)
MARKER = 1
"""
NEW = """SKIP_TEMPLATES = ()
def skip_template(name, lang=None):
    if name == "partials/next_chapter.html" or name.startswith("lanka/"):
        return True  # This bilingual announcement has its own EN/RU control.
    return False if lang in ("en", "kk", "be") else name.startswith(SKIP_TEMPLATES)
MARKER = 1
"""


def commit(app, source):
    path = app / "services/i18n.py"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(source)
    (app / "i18n").mkdir(exist_ok=True)
    (app / "i18n/en.json").write_text('{"Кнопка": "Button"}')
    subprocess.run(["git", "-C", str(app), "add", "."], check=True)
    subprocess.run(
        ["git", "-C", str(app), "commit", "-qm", "Fixture"],
        check=True,
    )
    return english_update.git(app, "rev-parse", "HEAD").decode().strip()


@pytest.fixture
def release(tmp_path, monkeypatch):
    app = tmp_path / "site"
    app.mkdir()
    subprocess.run(["git", "init", "-q", str(app)], check=True)
    subprocess.run(["git", "-C", str(app), "config", "user.name", "Fixture"], check=True)
    subprocess.run(["git", "-C", str(app), "config", "user.email", "fixture@example.invalid"], check=True)
    old = commit(app, OLD)
    partial = commit(app, PARTIAL)
    target = commit(app, NEW)
    monkeypatch.setattr(english_update, "BRAND_ASSETS", ())
    monkeypatch.setattr(english_update, "EXTRA_FILES", ())
    monkeypatch.setattr(english_update, "BASES", {"services/i18n.py": (old, partial)})
    return app, target


@pytest.mark.parametrize("source", [OLD, PARTIAL, PARTIAL.replace("  # This bilingual announcement has its own EN/RU control.", "")])
def test_installer_preserves_local_edits_and_supports_partial_update(release, source):
    app, target = release
    local = source + "\n# Server-only customisation\n"
    (app / "services/i18n.py").write_text(local)
    (app / "i18n/en.json").write_text('{"Server-only label": "Keep me"}')
    changes = english_update.prepare(app, target)
    assert (app / "services/i18n.py").read_text() == local
    assert b"# Server-only customisation" in changes["services/i18n.py"]
    assert b'name.startswith("lanka/")' in changes["services/i18n.py"]
    if source != OLD and "# This bilingual" not in source:
        assert b"# This bilingual" not in changes["services/i18n.py"]
    assert json.loads(changes["i18n/en.json"])["Server-only label"] == "Keep me"
    for name, content in changes.items():
        (app / name).write_bytes(content)
    assert english_update.prepare(app, target) == {}


def test_installer_leaves_live_files_untouched_when_rules_conflict(release):
    app, target = release
    local = PARTIAL.replace('return False if lang in ("kk", "be") else name.startswith(SKIP_TEMPLATES)', 'return "SERVER_CUSTOM_RULE"')
    (app / "services/i18n.py").write_text(local)
    dictionary = (app / "i18n/en.json").read_bytes()
    with pytest.raises(RuntimeError, match="Local edits overlap"):
        english_update.prepare(app, target)
    assert (app / "services/i18n.py").read_text() == local
    assert (app / "i18n/en.json").read_bytes() == dictionary


def test_install_restores_existing_and_removes_new_assets_on_failed_health(tmp_path, monkeypatch):
    app = tmp_path / 'site'
    app.mkdir()
    (app / 'old.png').write_bytes(b'old-logo')
    monkeypatch.setattr(english_update, 'BACKUP_ROOT', tmp_path)
    monkeypatch.setattr(english_update.subprocess, 'run', lambda *args, **kw: None)
    def fail():
        assert (app / 'old.png').read_bytes() == b'new-logo'
        assert (app / 'static/brand/new.png').read_bytes() == b'new-icon'
        raise RuntimeError('health failed')
    monkeypatch.setattr(english_update, 'check_service', fail)
    with pytest.raises(RuntimeError, match='health failed'):
        english_update.install(app, {'old.png': b'new-logo', 'static/brand/new.png': b'new-icon'})
    assert (app / 'old.png').read_bytes() == b'old-logo'
    assert not (app / 'static/brand/new.png').exists()


@pytest.mark.parametrize('installed', [False, True])
def test_path_update_preserves_changed_single_line_search_template(release, monkeypatch, installed):
    app, _ = release
    name = 'templates/discover/layout.html'
    old = b'/static/favicon.png'
    new = b'/static/brand/nuvora-icon-64.png'
    baseline = b'<html lang="ru"><link rel="icon" href="' + old + b'"><body>Search</body></html>\n'
    path = app / name
    path.parent.mkdir(parents=True)
    path.write_bytes(baseline)
    base = commit(app, NEW)
    path.write_bytes(baseline.replace(old, new))
    target = commit(app, NEW)
    monkeypatch.setattr(english_update, 'BASES', {name: (base,)})
    monkeypatch.setattr(english_update, 'PATH_ONLY_UPDATES', {name: (base, ((old, new),))})
    local = baseline.replace(b'lang="ru"', b'lang="{{ html_lang() }}"').replace(b'</body>', b'<aside>Server-only</aside></body>')
    if installed:
        local = local.replace(old, new)
    path.write_bytes(local)
    changes = english_update.prepare(app, target)
    assert path.read_bytes() == local
    assert changes.get(name, local) == local.replace(old, new)
    for file, content in changes.items():
        (app / file).write_bytes(content)
    assert english_update.prepare(app, target) == {}
    path.write_bytes(local.replace(new if installed else old, b'/private/custom-icon.png'))
    with pytest.raises(RuntimeError, match='Unknown brand asset URL'):
        english_update.prepare(app, target)
    path.write_bytes(local)
    path.write_bytes(baseline.replace(old, new) + b'Unexpected upstream template change')
    unexpected = commit(app, NEW)
    path.write_bytes(local)
    with pytest.raises(RuntimeError, match='Unexpected changes beyond'):
        english_update.prepare(app, unexpected)
    assert path.read_bytes() == local


def test_install_backs_up_sqlite_database(tmp_path, monkeypatch):
    import sqlite3
    app=tmp_path/'site';app.mkdir()
    with sqlite3.connect(app/'quant.db') as db:
        db.execute('CREATE TABLE records (id INTEGER PRIMARY KEY, value TEXT)')
        db.execute('INSERT INTO records VALUES (1, ?)', ('existing data',))
    (app/'old.txt').write_bytes(b'old')
    monkeypatch.setattr(english_update,'BACKUP_ROOT',tmp_path)
    monkeypatch.setattr(english_update.subprocess,'run',lambda *args,**kw: None)
    monkeypatch.setattr(english_update,'check_service',lambda:None)
    english_update.install(app,{'old.txt':b'new'})
    backup=next(tmp_path.glob('nuvora-english-*'))
    with sqlite3.connect(backup/'quant.db') as db:
        assert db.execute('SELECT value FROM records').fetchone()==('existing data',)
    assert (app/'old.txt').read_bytes()==b'new'
