# -*- coding: utf-8 -*-
"""Find why the keeper runs but never starts uvicorn.

Suspicion: the keeper loop calls alive() before any start(), and start() writes
pool.pid via `setsid nohup ... &` whose $! is the setsid pid; if uvicorn exits
immediately the pid file still appears, so "pid = none" means start() itself
never ran or failed at the env sourcing step. Read the keeper log and run its
start() body by hand to surface the real error.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from remote_exec import connect, run  # noqa: E402

CMD = r"""
echo '=== keeper log ==='
cat /var/log/relay-keeper.log 2>/dev/null || echo 'no log at all'
echo
echo '=== keeper processes (full cmdline) ==='
for pid in $(pgrep -f 'relay-keeper.sh'); do
  echo "  pid=$pid: $(tr '\0' ' ' < /proc/$pid/cmdline 2>/dev/null)"
done
echo '=== is the loop even cycling? add a marker ==='
echo '=== try start() manually, capturing errors ==='
cd /opt/relay-pool || exit 1
set -a; . /opt/relay-pool/.env.service; set +a
echo "  key loaded: ${#CHATGPT2API_AUTH_KEY} chars"
export HTTP_PROXY=http://127.0.0.1:7890
export HTTPS_PROXY=http://127.0.0.1:7890
export NO_PROXY=127.0.0.1,localhost
export PYTHONIOENCODING=utf-8
unset SSL_CERT_FILE SSL_CERT_DIR
timeout 25 .venv/bin/python -m uvicorn main:app --host 127.0.0.1 --port 38651 --log-level info > /tmp/manual_start.log 2>&1 &
MPID=$!
echo "  manual pid=$MPID"
for i in $(seq 1 30); do
  if grep -q 'Application startup complete' /tmp/manual_start.log 2>/dev/null; then
    echo "  startup complete after $((i*500))ms"; break
  fi
  sleep 0.5
done
echo '=== startup log (first 15 / last 10) ==='
head -15 /tmp/manual_start.log
echo '  ...'
tail -10 /tmp/manual_start.log
/opt/relay-pool/.venv/bin/python -c "import socket;s=socket.socket();s.settimeout(1);print('  38651:', 'OPEN' if s.connect_ex(('127.0.0.1',38651))==0 else 'closed');s.close()"
kill $MPID 2>/dev/null || true
rm -f /tmp/manual_start.log
"""


def main() -> int:
    cli = connect()
    try:
        return run(cli, CMD, timeout=120)
    finally:
        cli.close()


if __name__ == "__main__":
    raise SystemExit(main())
