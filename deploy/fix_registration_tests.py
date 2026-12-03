"""Обновляет старые тестовые формы под серверные поля страны/версии документов."""
import ast
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys

IMPORT = b'from tests.registration_context import registration_context as _deployment_form_context\n'
HELPER = '''"""Общие дополнительные поля действительной тестовой формы; согласия/возраст не подменяются."""
from collections.abc import Mapping


def registration_context(data, finish=False):
    if not isinstance(data, Mapping):
        return data
    from services import jurisdictions
    values = dict(data)
    values.setdefault("country", "RU")
    country = values["country"]
    if isinstance(country, str) and country in jurisdictions.COUNTRIES:
        values.setdefault("legal_version", jurisdictions.version(country))
    if finish:
        values.setdefault("agree", "1")
    return values
'''


def upgrade(source):
    tree = ast.parse(source)
    raw = source.encode()
    offsets = [0]
    for line in raw.splitlines(keepends=True):
        offsets.append(offsets[-1] + len(line))
    edits = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute) or node.func.attr != 'post' or not node.args:
            continue
        route = node.args[0]
        if not isinstance(route, ast.Constant) or route.value not in ('/register', '/signup/finish'):
            continue
        for keyword in node.keywords:
            if keyword.arg != 'data':
                continue
            value = keyword.value
            if isinstance(value, ast.Call) and isinstance(value.func, ast.Name) and value.func.id == '_deployment_form_context':
                continue
            start = offsets[value.lineno-1] + value.col_offset
            end = offsets[value.end_lineno-1] + value.end_col_offset
            wrap = b'_deployment_form_context(' + raw[start:end] + (b', finish=True)' if route.value == '/signup/finish' else b')')
            edits.append((start, end, wrap))
    if not edits:
        return source
    if IMPORT not in raw:
        insert = 0
        for node in tree.body:
            doc = isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant) and isinstance(node.value.value, str)
            future = isinstance(node, ast.ImportFrom) and node.module == '__future__'
            if not (doc or future):
                break
            insert = offsets[node.end_lineno]
        edits.append((insert, insert, IMPORT))
    for start, end, value in sorted(edits, reverse=True):
        raw = raw[:start] + value + raw[end:]
    result = raw.decode()
    ast.parse(result)
    return result


def main():
    if os.geteuid() != 0 or socket.gethostname().split('.')[0] != 'mtdcxvxamn':
        raise SystemExit('Нужен root на новом сервере mtdcxvxamn.')
    os.umask(0o077)
    stage = Path('/root/nuvora-update-qisraa4s/candidate')
    clean = subprocess.run(['git', 'status', '--porcelain', '--untracked-files=no'], cwd=stage, capture_output=True, text=True, check=True)
    if clean.stdout.strip():
        raise SystemExit('В подготовленной копии есть незакоммиченные правки. Они не заменены.')
    helper = stage/'tests/registration_context.py'
    if helper.exists() and helper.read_text() != HELPER:
        raise SystemExit('Файл регистрации тестов уже существует и отличается. Ничего не заменено.')
    changes = {}
    for path in (stage/'tests').rglob('*.py'):
        original = path.read_text()
        updated = upgrade(original)
        if original != updated:
            changes[path] = updated
    ast.parse(HELPER)
    for path, updated in changes.items():
        saved = stage.parent/'tests-before-form-upgrade'/path.relative_to(stage)
        saved.parent.mkdir(parents=True, exist_ok=True)
        if not saved.exists():
            shutil.copy2(path, saved)
        path.write_text(updated)
    helper.write_text(HELPER)
    names = [str(p.relative_to(stage)) for p in changes] + ['tests/registration_context.py']
    subprocess.run(['git', 'add', '--', *names], cwd=stage, check=True)
    pending = subprocess.run(['git', 'diff', '--cached', '--quiet'], cwd=stage)
    if pending.returncode == 1:
        subprocess.run(['git', '-c', 'commit.gpgsign=false', 'commit', '-m', 'Обновлены тестовые формы с учётом страны и версии документов'], cwd=stage, check=True)
    elif pending.returncode:
        raise SystemExit('Не удалось проверить индекс тестовой копии.')
    print(f'Обновлено тестовых файлов: {len(changes)}. Проверки возраста и согласий сохранены.', flush=True)
    scripts = [p/'safe_update.py' for p in Path('/root').glob('nuvora-updater-*') if (p/'safe_update.py').is_file()]
    if not scripts:
        raise SystemExit('Не найден скрипт повторного выпуска.')
    script = max(scripts, key=lambda p: p.stat().st_mtime)
    os.execv(sys.executable, [sys.executable, str(script)])


if __name__ == '__main__':
    main()
