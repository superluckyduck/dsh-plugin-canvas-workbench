# -*- coding: utf-8 -*-
"""Recover from the hung keeper install.

The previous run killed the relay, then the shell hung (exit -1) while starting
the keeper — most likely `crontab -l` blocking or setsid inheriting the channel.
Do the steps separately and verify each, starting by getting the relay back up.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from remote_exec import connect, run  # noqa: E402

STEP1 = r"""
echo '=== current state ==='
echo "relay pidfile: $(cat /opt/relay-pool/pool.pid 2>/dev/null || echo none)"
pgrep -fa 'uvicorn main:app' | head -3 || echo '  no uvicorn'
pgrep -fa 'relay-keeper' | head -3 || echo '  no keeper'
/opt/relay-pool/.venv/bin/python -c "import socket;s=socket.socket();s.settimeout(1);print('  38651:', 'OPEN' if s.connect_ex(('127.0.0.1',38651))==0 else 'closed');s.close()"
echo '=== keeper script exists? ==='
ls -l /opt/relay-pool/relay-keeper.sh 2>/dev/null || echo 'missing'
echo '=== keeper log ==='
tail -5 /var/log/relay-keeper.log 2>/dev/null || echo 'no log'
"""


def main() -> int:
    cli = connect()
    try:
        return run(cli, STEP1, timeout=60)
    finally:
        cli.close()


if __name__ == "__main__":
    raise SystemExit(main())
