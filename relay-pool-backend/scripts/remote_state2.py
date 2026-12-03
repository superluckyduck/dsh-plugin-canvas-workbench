# -*- coding: utf-8 -*-
"""Check state after the keeper start returned exit -1.

The SSH channel returns -1 whenever the remote shell is killed by pkill'ing a
process group that overlaps it (pkill -f 'uvicorn main:app' can match the shell
if the pattern text appears in its own cmdline). Verify by observation only.
"""
from __future__ import annotations

import socket
import sys

sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent))

from remote_exec import connect, run  # noqa: E402


def port_open(host: str = "eizq1497375.bohrium.tech", port: int = 50001) -> bool:
    try:
        s = socket.create_connection((host, port), timeout=6)
        s.close()
        return True
    except Exception:
        return False


def main() -> int:
    print("=== observed from here (no reliance on the remote shell) ===")
    print(f"  50001 reachable: {port_open()}")
    try:
        cli = connect()
    except Exception as e:
        print(f"  ssh connect failed: {type(e).__name__}: {e}")
        return 1
    try:
        return run(cli, r"""
echo '=== keeper log ==='
cat /var/log/relay-keeper.log 2>/dev/null || echo 'no log'
echo '=== processes ==='
pgrep -fa 'relay-keeper' | grep -v grep | head -3 || echo '  no keeper proc'
pgrep -fa 'uvicorn' | grep -v grep | head -3 || echo '  no uvicorn proc'
echo '=== port 38651 ==='
/opt/relay-pool/.venv/bin/python -c "import socket;s=socket.socket();s.settimeout(1);print('  38651:', 'OPEN' if s.connect_ex(('127.0.0.1',38651))==0 else 'closed');s.close()"
""", timeout=60)
    finally:
        cli.close()


if __name__ == "__main__":
    raise SystemExit(main())
