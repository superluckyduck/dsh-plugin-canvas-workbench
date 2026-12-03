# -*- coding: utf-8 -*-
"""Diagnose why the relay process is alive but not listening.

Symptoms: pid alive, nothing on 38651, empty log, curl reports 502 (a stray
proxy answering, not uvicorn).
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from remote_exec import connect, run  # noqa: E402

CMD = r"""
echo '=== processes ==='
ps -ef | grep -E 'uvicorn|main:app' | grep -v grep || echo 'none'
echo '=== log size ==='
ls -l /var/log/relay-pool.log 2>/dev/null
echo '=== log content (raw) ==='
cat /var/log/relay-pool.log 2>/dev/null | head -40
echo '=== manual foreground run (5s) ==='
cd /opt/relay-pool
set -a; . /opt/relay-pool/.env.service; set +a
export HTTP_PROXY=http://127.0.0.1:7890 HTTPS_PROXY=http://127.0.0.1:7890
export NO_PROXY=127.0.0.1,localhost PYTHONIOENCODING=utf-8
unset SSL_CERT_FILE SSL_CERT_DIR
timeout 6 .venv/bin/python -c "
import main
print('main imported ok')
" 2>&1 | head -30
echo '=== python can bind? ==='
.venv/bin/python -c "
import socket
s=socket.socket(); s.bind(('127.0.0.1',38651)); s.listen(1); print('bind 38651 OK'); s.close()
" 2>&1
"""


def main() -> int:
    cli = connect()
    try:
        return run(cli, CMD, timeout=120)
    finally:
        cli.close()


if __name__ == "__main__":
    raise SystemExit(main())
