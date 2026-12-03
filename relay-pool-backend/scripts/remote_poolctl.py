# -*- coding: utf-8 -*-
"""Run the relay without systemd (this host is a container, PID 1 is not systemd).

Why: `systemctl` exists but fails with "System has not been booted with systemd
as init system (PID 1)". So the unit file approach is dead here. We instead use
setsid + nohup so the process outlives the SSH session, write a pidfile, and
provide start/stop/status subcommands for later use.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from remote_exec import connect, run  # noqa: E402

START = r"""
set -e
cd /opt/relay-pool
# refuse to double-start
if [ -f /opt/relay-pool/pool.pid ] && kill -0 "$(cat /opt/relay-pool/pool.pid)" 2>/dev/null; then
  echo "already running pid $(cat /opt/relay-pool/pool.pid)"
  exit 0
fi
set -a
. /opt/relay-pool/.env.service
set +a
export HTTP_PROXY=http://127.0.0.1:7890
export HTTPS_PROXY=http://127.0.0.1:7890
export NO_PROXY=127.0.0.1,localhost
export PYTHONIOENCODING=utf-8
unset SSL_CERT_FILE
unset SSL_CERT_DIR
: > /var/log/relay-pool.log
setsid nohup /opt/relay-pool/.venv/bin/python -m uvicorn main:app \
  --host 127.0.0.1 --port 38651 --log-level info \
  >> /var/log/relay-pool.log 2>&1 < /dev/null &
echo $! > /opt/relay-pool/pool.pid
echo "spawned pid $(cat /opt/relay-pool/pool.pid)"
"""

STATUS = r"""
echo '=== pid ==='
PID=$(cat /opt/relay-pool/pool.pid 2>/dev/null || echo none)
echo "pidfile=$PID alive=$(kill -0 $PID 2>/dev/null && echo yes || echo no)"
echo '=== listener ==='
(ss -lntp 2>/dev/null | grep 38651 || echo 'NOT LISTENING')
echo '=== health ==='
curl -sS -o /dev/null -w 'http:%{http_code}\n' -m 8 http://127.0.0.1:38651/ 2>/dev/null
echo '=== log tail ==='
tail -15 /var/log/relay-pool.log 2>/dev/null
"""


def main() -> int:
    action = sys.argv[1] if len(sys.argv) > 1 else "start"
    cmd = {"start": START, "status": STATUS, "stop": ""}.get(action, START)
    if action == "stop":
        cmd = "kill $(cat /opt/relay-pool/pool.pid) 2>/dev/null; rm -f /opt/relay-pool/pool.pid; echo stopped"
    cli = connect()
    try:
        return run(cli, cmd, timeout=120)
    finally:
        cli.close()


if __name__ == "__main__":
    raise SystemExit(main())
