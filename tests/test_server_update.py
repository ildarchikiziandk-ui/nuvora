import os
from pathlib import Path
import sqlite3
import subprocess
from types import SimpleNamespace

import pytest
from deploy import safe_update as updater
from deploy.server_update_merge import auth_block, resolve


def shell(repo, *args):
    return subprocess.check_output(['git', '-C', str(repo), *args], text=True).strip()


def repository(path):
    path.mkdir()
    shell(path, 'init', '-q', '-b', 'ildarrr')
    shell(path, 'config', 'user.name', 'Update test')
    shell(path, 'config', 'user.email', 'test@localhost')
    return path


def commit(repo):
    shell(repo, 'add', '-A')
    shell(repo, '-c', 'commit.gpgsign=false', 'commit', '-qm', 'fixture')
    return shell(repo, 'rev-parse', 'HEAD')


def conflict(ours, base, theirs):
    return '<<<<<<< HEAD\n'+ours+'||||||| old\n'+base+'=======\n'+theirs+'>>>>>>> incoming\n'


def test_known_templates_keep_legal_fields_and_age_input():
    text = '<form>\n'+conflict('  {% include "legal/registration_consents.html" %}\n', '<p>old</p>\n', '  {% include "partials/registration_age.html" %}\n<p>old</p>\n')+'</form>\n'
    result = resolve('templates/register.html', text)
    assert result.count('partials/registration_age.html') == 1
    assert result.count('legal/registration_consents.html') == 1
    assert '<p>old</p>' not in result and '<<<<<<<' not in result
    with pytest.raises(ValueError):
        resolve('templates/register.html', text+text)


def test_terms_and_admin_keep_both_features():
    terms = resolve('templates/terms.html', conflict('{{ operator.name }}\n', '', '{{ ui_lang() }}\n'))
    assert 'operator.name' in terms and 'ui_lang()' in terms
    admin = resolve('routers/admin.py', 'result = dict(\n'+conflict('    legal_processors="local",\n    ai_flags=old,\n', '    ai_flags=old,\n', '    ai_flags=ai_flags, ai_details=ai_details,\n')+')\n')
    assert 'legal_processors=' in admin and 'ai_details=' in admin and 'ai_flags=old' not in admin


def test_auth_merger_retains_country_checks_and_private_birth_date():
    ours = '        return fail(f"Регистрация доступна с {jurisdictions.COUNTRIES.get(country, {}).get(\'age\', config.MIN_AGE)} лет")\n    country_error = jurisdictions.validate(country, legal_version)\n'
    theirs = '        return fail("age")\n    try:\n        parsed_birth_date = ages.parse_birth_date(birth_date)\n    except ValueError as error:\n        return fail(str(error))\n    if not public:\n        return fail("public")\n    user.private_birth_date = parsed_birth_date\n'
    result = auth_block(ours, '', theirs)
    assert 'jurisdictions.validate' in result and 'ages.parse_birth_date' in result
    assert 'if not public:' not in result
    constructor = auth_block('    pd_consent_version=jurisdictions.version(country),\n    legal_country=country, is_private=not bool(public))\n', '', 'private_birth_date=parsed_birth_date')
    assert 'legal_country=country' in constructor and 'is_private=not bool(public)' in constructor
    assert 'private_birth_date=parsed_birth_date' in constructor and 'age_policy_version=' in constructor
    with pytest.raises(ValueError):
        auth_block('unknown replacement', '', 'other replacement')


@pytest.mark.parametrize('name', ['../outside', '/etc/passwd', '.git/config', '.env', 'school/.env', 'uploads/photo.jpg', 'data/ai/model.gguf', 'quant.db-wal', 'venv/bin/python'])
def test_runtime_and_secret_paths_are_never_replaced(name):
    with pytest.raises(updater.Stop):
        updater.checked_path(name)


def test_online_sqlite_backup_contains_wal(tmp_path):
    source = tmp_path/'source.db'
    db = sqlite3.connect(source)
    db.execute('PRAGMA journal_mode=WAL')
    db.execute('CREATE TABLE posts(value TEXT)')
    db.execute('INSERT INTO posts VALUES (?)', ('not lost',))
    db.commit()
    assert Path(str(source)+'-wal').exists()
    updater.sqlite_backup(source, tmp_path/'backup.db')
    with sqlite3.connect(tmp_path/'backup.db') as check:
        assert check.execute('SELECT value FROM posts').fetchall() == [('not lost',)]
        assert check.execute('PRAGMA integrity_check').fetchall() == [('ok',)]
    db.close()


def test_comparison_uses_private_index_and_detects_later_edits(tmp_path):
    app = repository(tmp_path/'app')
    (app/'a.py').write_text('before\n')
    commit(app)
    (app/'a.py').write_text('private edit\n')
    stage = tmp_path/'stage'
    subprocess.check_call(['git', 'clone', '-q', '--shared', str(app), str(stage)])
    shell(stage, 'config', 'user.name', 'Update test')
    shell(stage, 'config', 'user.email', 'test@localhost')
    (stage/'a.py').write_text('private edit\n')
    snap = commit(stage)
    original_index = (app/'.git/index').read_bytes()
    updater.live_matches(app, stage, snap, tmp_path/'private.index')
    assert (app/'.git/index').read_bytes() == original_index
    (app/'a.py').write_text('newer private edit\n')
    with pytest.raises(updater.Stop):
        updater.live_matches(app, stage, snap, tmp_path/'second.index')
    assert (app/'a.py').read_text() == 'newer private edit\n'


@pytest.mark.parametrize('success', [True, False])
def test_cutover_and_failed_boot_preserve_data_and_server_code(tmp_path, monkeypatch, success):
    app = repository(tmp_path/'app')
    (app/'a.py').write_text('original\n')
    before = commit(app)
    (app/'a.py').write_text('server-only edit\n')
    (app/'.env').write_text('SECRET_KEY=fixture-kept-as-is\n')
    db = app/'quant.db'
    with sqlite3.connect(db) as connection:
        connection.execute('CREATE TABLE posts(value TEXT)')
        connection.execute('INSERT INTO posts VALUES ("keep me")')
    stage = tmp_path/'stage'
    subprocess.check_call(['git', 'clone', '-q', '--shared', str(app), str(stage)])
    shell(stage, 'config', 'user.name', 'Update test')
    shell(stage, 'config', 'user.email', 'test@localhost')
    (stage/'a.py').write_text('server-only edit\n')
    snapshot = commit(stage)
    (stage/'a.py').write_text('server-only edit\nnew feature\n')
    (stage/'new.py').write_text('new feature\n')
    merged = commit(stage)
    folder = tmp_path/'backup'
    folder.mkdir()
    original = updater.run
    operations = []
    def run(args, *a, **kw):
        if str(args[0]) == 'systemctl':
            operations.append([str(x) for x in args])
            return subprocess.CompletedProcess(args, 0, b'', b'')
        return original(args, *a, **kw)
    monkeypatch.setattr(updater, 'run', run)
    monkeypatch.setattr(updater.pwd, 'getpwnam', lambda _: SimpleNamespace(pw_uid=os.getuid(), pw_gid=os.getgid()))
    monkeypatch.setattr(updater, 'health', lambda include_lanka=True, *a, **kw: success or not include_lanka)
    cfg = {'database': str(db), 'uploads': str(app/'uploads')}
    index = (app/'.git/index').read_bytes()
    if success:
        updater.deploy(app, stage, snapshot, merged, folder, cfg)
        assert (app/'new.py').exists()
        assert (app/'a.py').read_text() == 'server-only edit\nnew feature\n'
        assert shell(app, 'rev-parse', 'HEAD') == merged
        assert (app/'.git/index').stat().st_mode & 0o044 == 0o044
        assert (app/'.git/refs/heads/ildarrr').stat().st_mode & 0o044 == 0o044
    else:
        with pytest.raises(updater.Stop):
            updater.deploy(app, stage, snapshot, merged, folder, cfg)
        assert (app/'a.py').read_text() == 'server-only edit\n'
        assert not (app/'new.py').exists()
        assert shell(app, 'rev-parse', 'HEAD') == before
        assert (app/'.git/index').read_bytes() == index
    assert (app/'.env').read_text() == 'SECRET_KEY=fixture-kept-as-is\n'
    with sqlite3.connect(db) as connection:
        assert connection.execute('SELECT value FROM posts').fetchall() == [('keep me',)]
    assert (folder/'data-backup/database-0.sqlite').exists()
    assert any(op[1] == 'stop' for op in operations)
    assert any(op[1] == 'start' for op in operations)


def test_service_secrets_are_not_written_to_diagnostic_log(tmp_path, monkeypatch):
    binary = tmp_path/'systemctl'
    binary.write_text('#!/bin/sh\necho "SECRET_KEY=private-runtime-value"\n')
    binary.chmod(0o755)
    monkeypatch.setenv('PATH', str(tmp_path)+os.pathsep+os.environ['PATH'])
    monkeypatch.setattr(updater, 'LOG', tmp_path/'checks.log')
    result = updater.run(['systemctl', 'show', 'nuvora', '-p', 'Environment', '--value'])
    assert b'private-runtime-value' in result.stdout
    assert 'private-runtime-value' not in updater.LOG.read_text()
