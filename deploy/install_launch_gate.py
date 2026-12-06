"""Install only the launch screen, preserving the server's local edits."""
from datetime import datetime
from pathlib import Path
import shutil
import subprocess

ROOT = Path("/opt/nuvora")
REF = "origin/ildarrr"


def source(name):
    return subprocess.check_output(["git", "show", f"{REF}:{name}"], cwd=ROOT).decode()


def main():
    changes = {name: source(name) for name in (
        "services/launch_gate.py", "templates/launch_wait.html",
        "templates/partials/next_chapter.html",
    )}
    css = "static/css/v3.css"
    marker = "/* Next chapter announcement. */"
    current = (ROOT / css).read_text()
    if marker not in current:
        changes[css] = current + "\n" + marker + source(css).split(marker, 1)[1]
    name = "main.py"
    current = (ROOT / name).read_text()
    if "app.add_middleware(LaunchGate)" not in current:
        needle = "app.add_middleware(LangMiddleware)"
        if current.count(needle) != 1:
            raise RuntimeError("Cannot locate middleware registration. No files changed.")
        changes[name] = current.replace(needle, needle + "\nfrom services.launch_gate import LaunchGate\napp.add_middleware(LaunchGate)", 1)
    name = "templates/packs/v3/slot_home.html"
    current = (ROOT / name).read_text()
    changes[name] = current.replace('{% include "partials/next_chapter.html" %}\n', "")
    for name, content in changes.items():
        if name.endswith(".py"):
            compile(content, name, "exec")
    backup = Path("/root") / ("nuvora-launch-" + datetime.now().strftime("%Y%m%d-%H%M%S-%f"))
    backup.mkdir()
    for name in changes:
        path = ROOT / name
        if path.exists():
            target = backup / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, target)
    try:
        owner = (ROOT / "main.py").stat()
        for name, content in changes.items():
            path = ROOT / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content)
            shutil.chown(path, user=owner.st_uid, group=owner.st_gid)
        subprocess.run(["systemctl", "restart", "nuvora"], check=True)
        subprocess.run(["curl", "--fail", "--silent", "--show-error", "--retry", "12",
                        "--retry-connrefused", "--retry-delay", "1",
                        "http://127.0.0.1:8000/healthz"], check=True)
    except Exception:
        for name in changes:
            saved = backup / name
            if saved.exists():
                shutil.copy2(saved, ROOT / name)
            else:
                (ROOT / name).unlink(missing_ok=True)
        subprocess.run(["systemctl", "restart", "nuvora"])
        raise
    print("\nLaunch screen installed. Opens 12 December 2026, 00:00 UTC+7.")
    print("Backup:", backup)


if __name__ == "__main__":
    main()
