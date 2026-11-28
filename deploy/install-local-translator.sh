#!/usr/bin/env bash
# Устанавливает только отдельную службу. Код работающего сайта не заменяет.
set -euo pipefail
umask 077
[ "$(id -u)" = 0 ] || { echo 'Запусти от root.'; exit 1; }
[ "$(hostname -s)" = mtdcxvxamn ] || { echo 'Стоп: нужен новый сервер mtdcxvxamn.'; exit 1; }
[ "$(. /etc/os-release; echo "$VERSION_ID")" = 24.04 ] || { echo 'Нужна Ubuntu 24.04.'; exit 1; }
python3 - <<'PY'
from pathlib import Path
import os, shutil
mem = {k: int(v.split()[0]) for k, v in (line.split(':', 1) for line in Path('/proc/meminfo').read_text().splitlines())}
if mem['MemTotal'] < 6 * 1024**2 or mem['MemAvailable'] < 4 * 1024**2 or (os.cpu_count() or 1) < 2:
    raise SystemExit('Недостаточно свободных ресурсов для безопасной подготовки модели. Пришли free -h и nproc.')
if shutil.disk_usage('/opt').free < 10 * 1024**3:
    raise SystemExit('Нужно хотя бы 10 ГБ свободного места.')
PY
base=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
target=/opt/nuvora-translator
[ ! -e "$target" ] || { echo 'Папка переводчика уже существует. Остановлено без перезаписи.'; exit 1; }
[ ! -e /etc/nuvora-translator.json ] || { echo 'Настройки переводчика уже существуют. Остановлено без перезаписи.'; exit 1; }
getent group nuvora >/dev/null || { echo 'Не найдена группа сайта nuvora.'; exit 1; }
apt-get update
apt-get install -y python3-venv libgomp1
id nuvora-translator >/dev/null 2>&1 || useradd --system --user-group --home-dir "$target" --shell /usr/sbin/nologin nuvora-translator
install -d -m 755 "$target"
install -m 644 "$base/local_translator/server.py" "$base/local_translator/prepare.py" "$base/local_translator/requirements.txt" "$target/"
python3 -m venv "$target/venv"
"$target/venv/bin/pip" install --index-url https://download.pytorch.org/whl/cpu torch==2.9.1
"$target/venv/bin/pip" install -r "$target/requirements.txt"
# Конвертация выполняется без root и с ограничением ресурсов отдельно от сайта.
install -d -o nuvora-translator -g nuvora-translator -m 700 "$target/.cache"
chown -R nuvora-translator:nuvora-translator "$target"
systemd-run --unit=nuvora-translator-prepare --wait --pipe --collect \
  -p User=nuvora-translator -p Group=nuvora-translator -p Nice=15 \
  -p CPUQuota=100% -p MemoryMax=4G -p Environment=HOME="$target" \
  "$target/venv/bin/python" "$target/prepare.py"
# Модель после подготовки доступна службе только для чтения.
chown -R root:root "$target"
chmod -R a+rX "$target"
chmod 755 "$target"
python3 - <<'PY'
import secrets, os, grp
from pathlib import Path
p = Path('/opt/nuvora-translator/token')
p.write_text(secrets.token_urlsafe(48))
os.chown(p, 0, grp.getgrnam('nuvora-translator').gr_gid)
p.chmod(0o640)
PY
install -m 644 "$base/local_translator/nuvora-translator.service" /etc/systemd/system/nuvora-translator.service
systemctl daemon-reload
systemctl enable --now nuvora-translator
for i in {1..60}; do
  if curl --noproxy '*' -fsS --max-time 2 http://127.0.0.1:8092/health >/dev/null; then
    echo 'Локальная служба готова. Код сайта пока не изменён.'
    exit 0
  fi
  sleep 1
done
echo 'Служба не запустилась. Пришли: journalctl -u nuvora-translator -n 30 --no-pager'
exit 1
