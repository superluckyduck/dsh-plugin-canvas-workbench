# -*- coding: utf-8 -*-
"""Start the keeper without pattern-killing anything.

Lesson: `pkill -f 'uvicorn main:app'` matched the very shell running it (its
command line contains that string), so the SSH channel died with exit -1 and the
keeper never started. Kill only PIDs read from the pidfile, and start the keeper
with nohup + disown so it is not tied to the channel.
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from remote_exec import connect  # noqa: E402

START = (
    "cd /opt/relay-pool && "
    "if [ -f pool.pid ]; then kill \"$(cat pool.pid)\" 2>/dev/null; sleep 1; fi; "
    "rm -f pool.pid /var/log/relay-keeper.log; "
    "nohup setsid /opt/relay-pool/relay-keeper.sh </dev/null >/dev/null 2>&1 & "
    "echo launched"
)


def sh(cli, cmd: str, timeout: int = 30) -> str:
    stdin, stdout, stderr = cli.exec_command(cmd, timeout=timeout)
    out = stdout.read().decode("utf-8", "replace").strip()
    code = stdout.channel.recv_exit_status()
    return f"{out} [exit {code}]"


def main() -> int:
    cli = connect()
    try:
        print("=== kill only the pidfile process, then launch ===")
        print(" ", sh(cli, START, timeout=25))

        # bounded poll on a growth signal: the keeper log must appear and grow
        last = ""
        for i in range(10):
            time.sleep(2)
            log = sh(cli, "wc -c < /var/log/relay-keeper.log 2>/dev/null || echo 0", timeout=15)
            up = sh(cli, "/opt/relay-pool/.venv/bin/python -c \"import socket;s=socket.socket();"
                          "s.settimeout(1);print('OPEN' if s.connect_ex(('127.0.0.1',38651))==0 else 'closed')\"",
                     timeout=15)
            print(f"  poll {i + 1}: keeper_log_bytes={log} relay38651={up}")
            if "OPEN" in up:
                break
            if log == last and i >= 3:
                print("  no growth in log; inspecting")
                break
            last = log

        print("=== keeper log ===")
        print(sh(cli, "cat /var/log/relay-keeper.log 2>/dev/null || echo EMPTY", timeout=20))
        print("=== survivors ===")
        print(sh(cli, "ps -eo pid,cmd | grep -E 'relay-keeper|uvicorn' | grep -v grep || echo none",
                 timeout=20))
        return 0
    finally:
        cli.close()


if __name__ == "__main__":
    raise SystemExit(main())
