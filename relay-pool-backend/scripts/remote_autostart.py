# -*- coding: utf-8 -*-
"""Make the relay survive reboots and crashes without systemd.

This box has systemd binaries but is not booted with systemd as PID 1, so
`systemctl enable` would silently do nothing. Instead:
  1. `relay-keeper.sh` runs a 30 s loop and restarts uvicorn if it is gone.
  2. `@reboot` in root's crontab starts the keeper on boot (cron is active here).

Idempotent: re-running replaces the keeper and re-installs the crontab line once.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from remote_exec import connect, run  # noqa: E402

KEEPER = r"""#!/bin/bash
# relay-pool keeper: restart uvicorn if it dies. No systemd on this box.
APP=/opt/relay-pool
LOG=/var/log/relay-pool.log
PIDF=$APP/pool.pid

start() {
  cd "$APP" || exit 1
  set -a; . "$APP/.env.service"; set +a
  export HTTP_PROXY=http://127.0.0.1:7890
  export HTTPS_PROXY=http://127.0.0.1:7890
  export NO_PROXY=127.0.0.1,localhost
  export PYTHONIOENCODING=utf-8
  unset SSL_CERT_FILE SSL_CERT_DIR
  setsid nohup .venv/bin/python -m uvicorn main:app --host 127.0.0.1 --port 38651 \
    --log-level info >> "$LOG" 2>&1 < /dev/null &
  echo $! > "$PIDF"
  echo "$(date '+%F %T') started pid=$(cat "$PIDF")" >> /var/log/relay-keeper.log
}

alive() {
  [ -f "$PIDF" ] || return 1
  kill -0 "$(cat "$PIDF")" 2>/dev/null || return 1
  return 0
}

echo "$(date '+%F %T') keeper online (pid $$)" >> /var/log/relay-keeper.log
while true; do
  if ! alive; then
    echo "$(date '+%F %T') relay down, restarting" >> /var/log/relay-keeper.log
    start
    sleep 5
  fi
  sleep 30
done
"""


def main() -> int:
    cli = connect()
    try:
        sftp = cli.open_sftp()
        with sftp.open("/opt/relay-pool/relay-keeper.sh", "w") as fh:
            fh.write(KEEPER.encode())
        sftp.close()
        return run(cli, r"""
chmod +x /opt/relay-pool/relay-keeper.sh
echo '=== kill the current unmanaged process so the keeper owns it ==='
OLD=$(cat /opt/relay-pool/pool.pid 2>/dev/null || echo '')
if [ -n "$OLD" ]; then kill "$OLD" 2>/dev/null || true; fi
sleep 2
rm -f /opt/relay-pool/pool.pid

echo '=== start keeper ==='
pkill -f 'relay-keeper.sh' 2>/dev/null || true
setsid nohup /opt/relay-pool/relay-keeper.sh > /dev/null 2>&1 < /dev/null &
sleep 4
echo "keeper pid: $(pgrep -f 'relay-keeper.sh' | tr '\n' ' ')"
echo "relay pid:  $(cat /opt/relay-pool/pool.pid 2>/dev/null)"
echo '=== keeper log ==='
tail -3 /var/log/relay-keeper.log

echo '=== crontab @reboot ==='
( crontab -l 2>/dev/null | grep -v 'relay-keeper'; echo '@reboot /opt/relay-pool/relay-keeper.sh' ) | crontab -
crontab -l | grep relay

echo '=== wait for startup then verify ==='
for i in $(seq 1 40); do
  if curl -sS --noproxy '*' -o /dev/null -m 3 http://127.0.0.1:38651/ 2>/dev/null; then echo "  up after $((i*250))ms"; break; fi
  sleep 0.25
done
KEY=$(grep '^CHATGPT2API_AUTH_KEY=' /opt/relay-pool/.env.service | cut -d= -f2-)
curl -sS --noproxy '*' -H "Authorization: Bearer $KEY" -o /dev/null -w '  api via 50001 -> %{http_code}\n' -m 15 http://127.0.0.1:50001/relay/api/accounts
""", timeout=180)
    finally:
        cli.close()


if __name__ == "__main__":
    raise SystemExit(main())
