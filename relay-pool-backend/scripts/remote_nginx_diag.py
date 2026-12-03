# -*- coding: utf-8 -*-
"""Diagnose the 500 returned by nginx in front of the relay."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from remote_exec import connect, run  # noqa: E402

CMD = r"""
echo '=== nginx error log (tail) ==='
for f in /var/log/nginx/error.log /var/log/nginx/relay.error.log; do
  [ -f "$f" ] && { echo "--- $f ---"; tail -15 "$f"; }
done
echo '=== nginx processes ==='
ps aux | grep '[n]ginx' | head -5
echo '=== upstream alive ==='
/opt/relay-pool/.venv/bin/python -c "import socket;s=socket.socket();s.settimeout(1);print('38651 ->',s.connect_ex(('127.0.0.1',38651)))"
echo '=== relay log tail ==='
tail -5 /var/log/relay-pool.log
echo '=== direct via python ==='
/opt/relay-pool/.venv/bin/python - <<'PY'
import urllib.request
op = urllib.request.build_opener(urllib.request.ProxyHandler({}))
try:
    with op.open("http://127.0.0.1:38651/", timeout=10) as r:
        print("direct root:", r.status, len(r.read()), "bytes")
except Exception as e:
    print("direct root ERR:", type(e).__name__, str(e)[:200])
PY
"""


def main() -> int:
    cli = connect()
    try:
        return run(cli, CMD, timeout=120)
    finally:
        cli.close()


if __name__ == "__main__":
    raise SystemExit(main())
