"""Apply the English UI update while preserving unrelated server edits."""
import argparse
import ast
from datetime import datetime
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import tempfile

APP = Path("/opt/nuvora")
BACKUP_ROOT = Path("/root")
BASES = {
    "main.py": ("3b800b6",),
    "services/launch_gate.py": ("3b800b6",),
    "templates/launch_wait.html": ("3b800b6",),
}
for _name in (
    "deps.py", "services/i18n.py", "services/text.py", "packs/v3/admin_more.py", "packs/v3/site_backup.py", "packs/v3/events.py", "packs/v3/seasons.py",
    "packs/v3/transport.py", "packs/v3/estatus.py", "templates/base.html",
    "templates/partials/lang_switch.html", "templates/packs/v3/estatus.html",
    "templates/packs/v3/unity_day.html",
):
    BASES[_name] = ("7bd7d41",)
for _name in ("services/content_translation.py", "routers/translation.py", "templates/partials/messages.html", "templates/partials/group_messages.html", "templates/partials/macros.html", "requirements.txt"):
    BASES[_name] = ("8339f06",)
BASES["deps.py"] = ("8339f06", "7bd7d41")
BASES["packs/v3/calls.py"] = ("00ce047",)
BASES["services/i18n.py"] = ("7bd7d41", "3b800b6")

for _name in (
    'main.py',
    'packs/v3/communities.py',
    'routers/misc.py',
    'routers/translation.py',
    'services/content_translation.py',
    'services/icons.py',
    'services/assets.py',
    'services/translation_provider.py',
    'static/css/translation.css',
    'static/errors/502.html',
    'static/js/more.js',
    'static/js/translation.js',
    'static/packs/appearance/accent.js',
    'static/packs/v3/events.js',
    'static/packs/z_design/design.js',
    'static/sw.js',
    'templates/about.html',
    'templates/bare.html',
    'templates/base.html',
    'templates/connection_check.html',
    'templates/discover/layout.html',
    'templates/discover/search.html',
    'templates/home.html',
    'templates/lanka/base.html',
    'templates/offline.html',
    'templates/packs/v3/app_install.html',
    'templates/packs/v3/dayyot.html',
    'templates/packs/v3/mar8.html',
    'templates/packs/v3/mom_day.html',
    'templates/partials/next_chapter.html',
    'templates/partials/macros.html',
):
    BASES[_name] = tuple(dict.fromkeys(BASES.get(_name, ("e6df601",)) + ("e6df601",)))

# Some server templates are one long line. Change only known asset URLs,
# preserving language, styling and other server-only markup byte for byte.
PATH_ONLY_UPDATES = {
    'static/errors/502.html': ("e6df601", (
        (b'/static/brand/logo-180.png', b'/static/brand/nuvora-icon-180.png'),
    )),
    'templates/bare.html': ("e6df601", (
        (b'/static/brand/logo-180.png', b'/static/brand/nuvora-icon-180.png'),
    )),
    'templates/connection_check.html': ("e6df601", (
        (b'/static/icon-512.png', b'/static/brand/nuvora-icon-512.png'),
    )),
    'templates/discover/layout.html': ("e6df601", (
        (b'/static/favicon.png', b'/static/brand/nuvora-icon-64.png'),
    )),
    'templates/discover/search.html': ("e6df601", (
        (b'/static/brand/logo-mark-warm.png', b'/static/brand/nuvora.svg'),
    )),
    'templates/home.html': ("e6df601", (
        (b'/static/brand/logo-180.png', b'/static/brand/nuvora-icon-180.png'),
    )),
    'templates/lanka/base.html': ("e6df601", (
        (b'/static/icon-192.png', b'/static/brand/nuvora-icon-192.png'),
    )),
    'templates/offline.html': ("e6df601", (
        (b'/static/brand/logo-180.png', b'/static/brand/nuvora-icon-180.png'),
    )),
    'templates/packs/v3/app_install.html': ("e6df601", (
        (b'/static/brand/logo-180.png', b'/static/brand/nuvora-icon-180.png'),
    )),
    'templates/packs/v3/dayyot.html': ("e6df601", (
        (b'/static/favicon.png', b'/static/brand/nuvora-icon-64.png'),
        (b'/static/brand/logo-180.png', b'/static/brand/nuvora-icon-180.png'),
    )),
    'templates/packs/v3/mar8.html': ("e6df601", (
        (b'/static/brand/logo-mark-warm.png', b'/static/brand/nuvora.svg'),
    )),
    'templates/packs/v3/mom_day.html': ("e6df601", (
        (b'/static/brand/season/logo-mom.png', b'/static/brand/nuvora.svg'),
    )),
    'templates/partials/next_chapter.html': ("e6df601", (
        (b'/static/brand/logo-mark-warm.png', b'/static/brand/nuvora.svg'),
    )),
}


BRAND_ASSETS = (
    'static/brand/logo-1024.png',
    'static/brand/logo-180.png',
    'static/brand/logo-dark.png',
    'static/brand/logo-mark-black.png',
    'static/brand/logo-mark-warm.png',
    'static/brand/logo-mark-white.png',
    'static/brand/logo-mono.png',
    'static/brand/logo-warm.png',
    'static/brand/team-badge.png',
    'static/brand/nuvora-team-badge.png',
    'static/brand/nuvora-dark.png',
    'static/brand/nuvora-icon-180.png',
    'static/brand/nuvora-icon-192.png',
    'static/brand/nuvora-icon-512.png',
    'static/brand/nuvora-icon-64.png',
    'static/brand/nuvora-mark-black.png',
    'static/brand/nuvora-mark-white.png',
    'static/brand/nuvora-mark.png',
    'static/brand/nuvora-mono.png',
    'static/brand/nuvora-warm.png',
    'static/brand/season/logo-mom.png',
    'static/brand/season/logo-ny.png',
    'static/favicon.png',
    'static/icon-192.png',
    'static/icon-512.png',
    'static/logo.svg',
    'static/brand/nuvora.svg',
)


def git(app, *args):
    return subprocess.check_output(["git", "-C", str(app), *args])


def prepare(app, revision):
    """Check all patches on copies before returning any proposed live changes."""
    changes = {}
    with tempfile.TemporaryDirectory(prefix="nuvora-english-check-") as directory:
        stage = Path(directory)
        for name, baselines in BASES.items():
            current = app / name
            if not current.is_file():
                raise RuntimeError(f"Missing file: {name}. No live files changed.")
            if name in PATH_ONLY_UPDATES:
                base, replacements = PATH_ONLY_UPDATES[name]
                baseline = git(app, "show", f"{base}:{name}")
                desired = git(app, "show", f"{revision}:{name}")
                expected = baseline
                for old, new in replacements:
                    expected = expected.replace(old, new)
                if expected != desired:
                    raise RuntimeError(f"Unexpected changes beyond the asset URL in {name}. No live files changed.")
                original = current.read_bytes()
                if not any(old in original or new in original for old, new in replacements):
                    raise RuntimeError(f"Unknown brand asset URL in {name}. No live files changed.")
                content = original
                for old, new in replacements:
                    content = content.replace(old, new)
                if content != original:
                    changes[name] = content
                continue
            copied = stage / name
            copied.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(current, copied)
            restored_comment = False
            comment = "  # This bilingual announcement has its own EN/RU control."
            if name == "services/i18n.py":
                original = copied.read_text()
                normalised = original
                for condition in (
                    'if name == "partials/next_chapter.html":',
                    'if name == "partials/next_chapter.html" or name.startswith("lanka/"):',
                ):
                    plain = condition + "\n        return True\n"
                    normalised = normalised.replace(plain, condition + "\n        return True" + comment + "\n")
                restored_comment = normalised != original
                if restored_comment:
                    copied.write_text(normalised)
            command = ["git", "apply", "--whitespace=nowarn"]
            for base in baselines:
                patch = git(app, "diff", "--binary", base, revision, "--", name)
                if not patch:
                    break
                check = subprocess.run(command + ["--check", "-"], cwd=stage, input=patch, capture_output=True)
                if check.returncode == 0:
                    subprocess.run(command + ["-"], cwd=stage, input=patch, check=True)
                    break
                reverse = subprocess.run(command + ["--reverse", "--check", "-"], cwd=stage, input=patch, capture_output=True)
                if reverse.returncode == 0:
                    break
            else:
                raise RuntimeError(
                    f"Local edits overlap in {name}. No live files changed.\n"
                    + check.stderr.decode(errors="replace")
                )
            content = copied.read_bytes()
            if restored_comment:
                content = content.replace(("        return True" + comment + "\n").encode(), b"        return True\n")
            if name.endswith(".py"):
                ast.parse(content, filename=name)
            if content != current.read_bytes():
                changes[name] = content

    for name in BRAND_ASSETS:
        desired = git(app, "show", f"{revision}:{name}")
        path = app / name
        if not path.exists() or path.read_bytes() != desired:
            changes[name] = desired

    name = "i18n/en.json"
    existing = json.loads((app / name).read_text())
    desired = json.loads(git(app, "show", f"{revision}:{name}"))
    existing.update(desired)
    content = (json.dumps(existing, ensure_ascii=False, indent=0) + "\n").encode()
    if content != (app / name).read_bytes():
        changes[name] = content
    return changes


def check_service():
    subprocess.run(
        ["curl", "--fail", "--silent", "--show-error", "--retry", "12",
         "--retry-connrefused", "--retry-delay", "1",
         "http://127.0.0.1:8000/healthz"],
        check=True,
    )


def install(app, changes):
    backup = BACKUP_ROOT / ("nuvora-english-" + datetime.now().strftime("%Y%m%d-%H%M%S-%f"))
    backup.mkdir()
    missing = [name for name in changes if not (app / name).exists()]
    (backup / "new_files.json").write_text(json.dumps(missing))
    for name in changes:
        if name in missing:
            continue
        destination = backup / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(app / name, destination)
    print("Backup:", backup, flush=True)
    subprocess.run(["systemctl", "stop", "nuvora"], check=True)
    try:
        for name, content in changes.items():
            destination = app / name
            destination.parent.mkdir(parents=True, exist_ok=True)
            original = destination.stat() if destination.exists() else destination.parent.stat()
            handle, temporary = tempfile.mkstemp(prefix=".english-", dir=destination.parent)
            try:
                with os.fdopen(handle, "wb") as stream:
                    stream.write(content)
                os.chmod(temporary, 0o644 if name in missing else stat.S_IMODE(original.st_mode))
                os.chown(temporary, original.st_uid, original.st_gid)
                os.replace(temporary, destination)
            finally:
                Path(temporary).unlink(missing_ok=True)
        subprocess.run(["systemctl", "start", "nuvora"], check=True)
        check_service()
    except Exception:
        subprocess.run(["systemctl", "stop", "nuvora"], check=False)
        for name in changes:
            if name in missing:
                (app / name).unlink(missing_ok=True)
            else:
                shutil.copy2(backup / name, app / name)
        subprocess.run(["systemctl", "start", "nuvora"], check=False)
        print("Previous files restored. Backup:", backup)
        raise
    print("\nEnglish interface installed. Verify it as a guest and signed-in member.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("revision", help="Fetched release commit")
    parser.add_argument("--check-only", action="store_true")
    args = parser.parse_args()
    revision = git(APP, "rev-parse", "--verify", args.revision + "^{commit}").decode().strip()
    changes = prepare(APP, revision)
    if not changes:
        print("This English update is already installed.")
        return
    if args.check_only:
        print("Patch checks passed. Proposed files:", len(changes))
        return
    if os.geteuid() != 0:
        raise SystemExit("Run as root.")
    subprocess.run([str(APP / "venv/bin/python"), "-m", "pip", "install", "langid==1.1.6"], check=True)
    install(APP, changes)


if __name__ == "__main__":
    main()
