# -*- coding: utf-8 -*-
"""Finish supervision: the supervisor program needs the auth key, which lives in
.env.service and supervisord does not source.

Fix: generate /opt/relay-pool/run-relay.sh that sources .env.service and then
execs uvicorn, and point the supervisor command at that wrapper. Then retire the
keeper loop so only one supervisor owns the port.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from remote_exec import connect, run  # noqa: E402

WRAPPER = r"""#!/bin/bash
# Entry point for supervisord: loads the relay's own env (auth key) then runs it.
set -a
. /opt/relay-pool/.env.service
set +a
export HTTP_PROXY=http://127.0.0.1:7890
export HTTPS_PROXY=http://127.0.0.1:7890
export NO_PROXY=127.0.0.1,localhost
export PYTHONIOENCODING=utf-8
unset SSL_CERT_FILE SSL_CERT_DIR
cd /opt/relay-pool || exit 1
exec /opt/relay-pool/.venv/bin/python -m uvicorn main:app \
  --host 127.0.0.1 --port 38651 --log-level info
"""

CONF = r"""[program:relay-pool]
; 本地号池反代（chatgpt2api-image）。出口走本机 127.0.0.1:7890 代理（英国）。
directory=/opt/relay-pool
command=/opt/relay-pool/run-relay.sh
autostart=true
autorestart=true
startsecs=8
startretries=10
stopsignal=TERM
stopwaitsecs=10
redirect_stderr=true
stdout_logfile=/var/log/relay-pool.log
stdout_logfile_maxbytes=20MB
stdout_logfile_backups=3
"""


def main() -> int:
    cli = connect()
    try:
        sftp = cli.open_sftp()
        with sftp.open("/opt/relay-pool/run-relay.sh", "w") as fh:
            fh.write(WRAPPER.encode())
        with sftp.open("/etc/supervisor/conf.d/relay-pool.conf", "w") as fh:
            fh.write(CONF.encode())
        sftp.close()
        return run(cli, r"""
chmod +x /opt/relay-pool/run-relay.sh
echo '=== stop keeper loop (supervisor now owns the relay) ==='
for p in $(pgrep -f 'relay-keeper.sh'); do kill "$p" 2>/dev/null && echo "  killed keeper $p"; done
sleep 2
if [ -f /opt/relay-pool/pool.pid ]; then kill "$(cat /opt/relay-pool/pool.pid)" 2>/dev/null; fi
sleep 2
rm -f /opt/relay-pool/pool.pid

echo '=== restart supervised program ==='
supervisorctl reread 2>&1 | tail -2
supervisorctl update 2>&1 | tail -2
sleep 3
supervisorctl restart relay-pool 2>&1 | tail -2
for i in $(seq 1 30); do
  st=$(supervisorctl status relay-pool 2>/dev/null | awk '{print $2}')
  [ "$st" = "RUNNING" ] && { echo "  RUNNING after $((i))s"; break; }
  sleep 1
done
echo '=== status ==='
supervisorctl status relay-pool
echo '=== port + api ==='
/opt/relay-pool/.venv/bin/python -c "import socket;s=socket.socket();s.settimeout(1);print('  38651:', 'OPEN' if s.connect_ex(('127.0.0.1',38651))==0 else 'closed');s.close()"
KEY=$(grep '^CHATGPT2API_AUTH_KEY=' /opt/relay-pool/.env.service | cut -d= -f2-)
curl -sS --noproxy '*' -H "Authorization: Bearer $KEY" -o /tmp/a.json -w '  /relay/api/accounts -> %{http_code}\n' -m 15 http://127.0.0.1:50001/relay/api/accounts
head -c 60 /tmp/a.json; echo; rm -f /tmp/a.json
echo '=== leftover keeper procs ==='
pgrep -fa relay-keeper.sh | grep -v grep || echo '  none (good)'
""", timeout=180)
    finally:
        cli.close()


if __name__ == "__main__":
    raise SystemExit(main())
