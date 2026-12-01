#!/usr/bin/env bash
# Run on the user's VPS after the reviewed application update, never in CI.
set -euo pipefail
APP_DIR=${NUVORA_APP_DIR:-/opt/nuvora}
if [ "$(id -u)" != 0 ]; then echo 'Запусти от root на сервере Nuvora.'; exit 1; fi
if ! command -v docker >/dev/null || ! docker compose version >/dev/null 2>&1; then
  echo 'Для SearXNG нужен Docker с Compose. Установи docker.io и docker-compose-v2 из репозитория Ubuntu и повтори запуск.'; exit 1
fi
cd "$APP_DIR/deploy/search"
mkdir -p runtime
python3 - <<'PY'
from pathlib import Path
import secrets
p=Path('runtime/settings.yml')
if not p.exists():p.write_text(Path('settings.example.yml').read_text().replace('REPLACE_WITH_RANDOM_SECRET',secrets.token_hex(32)))
PY
docker compose -f compose.yml up -d
python3 - <<'PY'
import time,urllib.request
opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
for attempt in range(15):
    try:
        with opener.open('http://127.0.0.1:8888/',timeout=2) as r:
            if r.status==200:break
    except OSError:time.sleep(2)
else:raise SystemExit('SearXNG не запустился. Проверь docker compose logs. Настройки Nuvora не изменены.')
PY
python3 - "$APP_DIR/.env" <<'PY'
from pathlib import Path
import sys
p=Path(sys.argv[1]);lines=p.read_text().splitlines();lines=[s for s in lines if not s.startswith('NUVORA_SEARCH_ENDPOINT=')];lines.append('NUVORA_SEARCH_ENDPOINT=http://127.0.0.1:8888/search');p.write_text('\n'.join(lines)+'\n');p.chmod(0o600)
PY
systemctl restart nuvora
echo 'SearXNG подключён. Открой /find и проверь запрос. Пустая выдача может означать недоступность источников.'
