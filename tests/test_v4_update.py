import importlib.util
from pathlib import Path
import pytest

spec=importlib.util.spec_from_file_location('v4_update',Path(__file__).parents[1]/'deploy/v4_update.py')
up=importlib.util.module_from_spec(spec);spec.loader.exec_module(up)


def test_merge_keeps_independent_private_edits():
    base=b'first\n'+b'middle\n'*20+b'last\n'
    current=base.replace(b'first',b'private first')
    target=base.replace(b'last',b'new last')
    result=up.merge(current,base,target,'sample.py')
    assert b'private first' in result and b'new last' in result
    with pytest.raises(RuntimeError,match='Рабочие файлы не изменены'):
        up.merge(b'server\n',b'base\n',b'release\n','sample.py')


def test_sqlite_backup_includes_wal_and_is_consistent(tmp_path):
    import sqlite3
    source=tmp_path/'source.db';target=tmp_path/'backup.db'
    with sqlite3.connect(source) as db:
        db.execute('PRAGMA journal_mode=WAL')
        db.execute('CREATE TABLE sample(value TEXT)')
        db.execute("INSERT INTO sample VALUES ('live data')");db.commit()
        up.db_copy(source,target)
        with sqlite3.connect(target) as copied:
            assert copied.execute('SELECT value FROM sample').fetchall()==[('live data',)]
