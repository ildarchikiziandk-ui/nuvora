"""Install the Lanka interface update without replacing local server changes."""
import http.client
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import tempfile
import time

APP = Path("/opt/nuvora")
BASE = "eb0fea5cc9b41e1bf9502d1704481bd3920c1b0c"
FILES = (
    "packs/lanka/routes.py", "packs/lanka/security.py",
    "static/lanka/choices.js", "static/lanka/map.js", "static/lanka/map-openlayers.js",
    "static/lanka/portal.css", "templates/lanka/base.html", "templates/lanka/login.html",
    "templates/lanka/map.html",
)
OLD_OPENLAYERS_HEAD = (
    b'{% block head %}<link rel="stylesheet" href="/static/lanka/openlayers-10.11.0.css?v={{ static_v }}">'
    b'<script defer src="/static/lanka/openlayers-10.11.0.js?v={{ static_v }}"></script>'
    b'<script defer src="/static/lanka/map-openlayers.js?v={{ static_v }}"></script>{% endblock %}'
)


def git(*args):
    return subprocess.check_output(
        ["git", "-c", f"safe.directory={APP}", "-C", str(APP), *args],
    ).rstrip(b"\n")


def git_file(commit, path):
    return subprocess.check_output(
        ["git", "-c", f"safe.directory={APP}", "-C", str(APP), "show", f"{commit}:{path}"],
    )


def allowed_prior(relative, current, expected):
    if current == expected or (relative == "static/lanka/map-openlayers.js" and current is None):
        return True
    if relative != "templates/lanka/map.html" or current is None:
        return False
    return current == re.sub(rb"{% block head %}.*?{% endblock %}", OLD_OPENLAYERS_HEAD, expected, count=1, flags=re.S)


def openlayers_available():
    assets = APP / "static" / "lanka"
    return all((assets / f"openlayers-10.11.0.{ext}").is_file() for ext in ("js", "css"))


def merge_leaflet(current, prior, release):
    if current is None:
        return release
    # Some earlier installations suppressed the Leaflet attribution prefix
    # directly after creating the map. The release already contains that change.
    original_init = b"const map = L.map(container).setView([7.75, 80.72], 7);\n"
    for value in (b"false", b"''", b'""'):
        prefix = b"map.attributionControl.setPrefix(" + value + b");\n"
        current = current.replace(original_init + prefix, original_init, 1)
    with tempfile.TemporaryDirectory(prefix="lanka-map-merge-") as directory:
        inputs = []
        for name, contents in (("current", current), ("base", prior), ("release", release)):
            path = Path(directory) / name
            path.write_bytes(contents)
            inputs.append(str(path))
        result = subprocess.run(["git", "merge-file", "-p", *inputs], capture_output=True)
    if result.returncode:
        raise SystemExit(
            "Локальные правки Leaflet пересекаются с обновлением. "
            "Сайт не изменён. Нужен вывод git diff eb0fea5 -- static/lanka/map.js из /opt/nuvora."
        )
    return result.stdout


def write_atomic(path, contents, mode, owner):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as handle:
        temporary = Path(handle.name)
        try:
            handle.write(contents)
            handle.flush()
            os.fchmod(handle.fileno(), mode)
            os.fchown(handle.fileno(), *owner)
            os.replace(temporary, path)
        finally:
            temporary.unlink(missing_ok=True)


def healthy(require_choices):
    deadline = time.monotonic() + 40
    while time.monotonic() < deadline:
        try:
            with_connection = http.client.HTTPConnection("127.0.0.1", 8000, timeout=3)
            try:
                def check(path):
                    with_connection.request("GET", path, headers={"Host": "nvra.pro"})
                    response = with_connection.getresponse()
                    return response.status == 200, response.read()
                up, _ = check("/healthz")
                portal, html = check("/lanka")
                if up and portal and (not require_choices or b"/static/lanka/choices.js" in html):
                    return
            finally:
                with_connection.close()
        except (OSError, http.client.HTTPException):
            pass
        time.sleep(1)
    raise RuntimeError("Проверка запуска Nuvora не прошла.")


def main():
    if os.geteuid() != 0 or len(sys.argv) != 2 or not re.fullmatch(r"[a-f0-9]{40}", sys.argv[1]):
        raise SystemExit("Запустите на сервере Nuvora от root, указав полный хеш выпуска.")
    os.umask(0o077)
    revision = sys.argv[1]
    git("fetch", "--no-tags", "https://github.com/ildarchikiziandk-ui/nuvora.git", revision)
    if git("rev-parse", f"{revision}^").decode() != BASE:
        raise SystemExit("Выпуск не соответствует версии этого установщика.")
    pending = []
    for relative in FILES:
        path = APP / relative
        if path.resolve() != path or not path.parent.is_dir():
            raise SystemExit(f"Неожиданный путь {relative}. Сайт не изменён.")
        new = git_file(revision, relative)
        original = path.read_bytes() if path.exists() else None
        if original == new:
            continue
        prior = None if relative == "static/lanka/choices.js" else git_file(BASE, relative)
        if not allowed_prior(relative, original, prior):
            if relative != "static/lanka/map.js":
                raise SystemExit(f"Локальная версия {relative} отличается. Сайт не изменён.")
            if original is not None and openlayers_available():
                print("Активная карта OpenLayers будет обновлена. Локальный файл резервной карты Leaflet сохранён.")
                continue
            new = merge_leaflet(original, prior, new)
            if new == original:
                continue
        if path.suffix == ".py":
            compile(new, str(path), "exec")
        metadata = path.stat() if original is not None else path.parent.stat()
        mode = stat.S_IMODE(metadata.st_mode) if original is not None else 0o644
        pending.append((path, original, new, mode, (metadata.st_uid, metadata.st_gid)))
    if not pending:
        healthy(True)
        print("Обновление уже установлено.")
        return
    backup = Path(tempfile.mkdtemp(prefix="lanka-interface-backup-", dir="/root"))
    for path, original, _, _, _ in pending:
        if original is not None:
            copy = backup / path.relative_to(APP)
            copy.parent.mkdir(parents=True, exist_ok=True)
            copy.write_bytes(original)
    applied = []
    try:
        for path, original, new, mode, owner in pending:
            write_atomic(path, new, mode, owner)
            applied.append((path, original, mode, owner))
        subprocess.run(["systemctl", "restart", "nuvora"], check=True)
        healthy(True)
    except BaseException:
        for path, original, mode, owner in reversed(applied):
            if original is None:
                path.unlink(missing_ok=True)
            else:
                write_atomic(path, original, mode, owner)
        subprocess.run(["systemctl", "restart", "nuvora"], check=True)
        healthy(False)
        raise
    print(f"Интерфейс обновлён. Резервная копия: {backup}")


if __name__ == "__main__":
    main()
