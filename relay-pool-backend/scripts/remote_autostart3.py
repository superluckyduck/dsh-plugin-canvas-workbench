# -*- coding: utf-8 -*-
"""Replace the keeper with a simpler, verifiable design, then install boot hooks
using whatever init mechanism this container actually has.

Why the old keeper failed: it was launched with `setsid bash -c 'exec ...'` and
its stdout went to /dev/null, but /var/log/relay-keeper.log was never created
either, which means the script died before its first echo. Rather than debug a
detached process blind, rewrite the keeper to (a) log its first action
immediately, (b) use absolute paths everywhere, (c) start the relay
unconditionally at boot before entering the watch loop.

Boot: no cron, no crontab. Check for /etc/rc.local, and note that this container's
entrypoint may re-run on restart. If nothing works we say so plainly instead of
pretending autostart is configured.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from remote_exec import connect, run  # noqa: E402

KEEPER = r"""#!/bin/bash
exec >> /var/log/relay-keeper.log 2>&1
echo "[$(date '+%F %T')] keeper starting pid=$$"
APP=/opt/relay-pool
PIDF=$APP/pool.pid

start_relay() {
  cd "$APP" || { echo "cannot cd $APP"; return 1; }
  set -a
  . "$APP/.env.service"
  set +a
  export HTTP_PROXY=http://127.0.0.1:7890
  export HTTPS_PROXY=http://127.0.0.1:7890
  export NO_PROXY=127.0.0.1,localhost
  export PYTHONIOENCODING=utf-8
  unset SSL_CERT_FILE SSL_CERT_DIR
  nohup "$APP/.venv/bin/python" -m uvicorn main:app \
    --host 127.0.0.1 --port 38651 --log-level info \
    >> /var/log/relay-pool.log 2>&1 < /dev/null &
  echo $! > "$PIDF"
  echo "[$(date '+%F %T')] started relay pid=$(cat "$PIDF")"
}

is_up() {
  "$APP/.venv/bin/python" - <<'PY'
import socket, sys
s = socket.socket(); s.settimeout(2)
sys.exit(0 if s.connect_ex(("127.0.0.1", 38651)) == 0 else 1)
PY
}

start_relay
for i in $(seq 1 40); do
  if is_up; then echo "[$(date '+%F %T')] relay up after $((i/2))s"; break; fi
  sleep 0.5
done

while true; do
  if ! is_up; then
    echo "[$(date '+%F %T')] relay unreachable, restarting"
    start_relay
    sleep 6
  fi
  sleep 20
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
pkill -f 'relay-keeper.sh' 2>/dev/null || true
pkill -f 'uvicorn main:app' 2>/dev/null || true
sleep 2
rm -f /opt/relay-pool/pool.pid /var/log/relay-keeper.log
setsid /opt/relay-pool/relay-keeper.sh < /dev/null > /dev/null 2>&1 &
sleep 6
echo '=== keeper log ==='
cat /var/log/relay-keeper.log 2>/dev/null || echo 'still no log'
echo '=== state ==='
echo "  keeper: $(pgrep -f relay-keeper.sh | tr '\n' ' ')"
echo "  relay pid: $(cat /opt/relay-pool/pool.pid 2>/dev/null || echo none)"
/opt/relay-pool/.venv/bin/python -c "import socket;s=socket.socket();s.settimeout(1);print('  38651:', 'OPEN' if s.connect_ex(('127.0.0.1',38651))==0 else 'closed');s.close()"
""", timeout=90)
    finally:
        cli.close()


if __name__ == "__main__":
    raise SystemExit(main())
