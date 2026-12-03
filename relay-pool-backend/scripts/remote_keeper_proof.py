# -*- coding: utf-8 -*-
"""Prove the keeper actually restarts the relay, then wire boot autostart.

1. Kill the uvicorn PID (from the pidfile only).
2. Poll until 38651 is open again and the log shows a new "started relay".
3. Install a boot hook matching whatever this container supports.
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from remote_exec import connect  # noqa: E402


def sh(cli, cmd: str, timeout: int = 30) -> str:
    stdin, stdout, _ = cli.exec_command(cmd, timeout=timeout)
    out = stdout.read().decode("utf-8", "replace").strip()
    stdout.channel.recv_exit_status()
    return out


UP = (
    "/opt/relay-pool/.venv/bin/python -c \"import socket;s=socket.socket();s.settimeout(1);"
    "print('OPEN' if s.connect_ex(('127.0.0.1',38651))==0 else 'closed')\""
)


def main() -> int:
    cli = connect()
    try:
        old = sh(cli, "cat /opt/relay-pool/pool.pid")
        print(f"=== current relay pid: {old} ===")
        print("killing it:", sh(cli, f"kill {old} 2>/dev/null; sleep 1; echo killed"))
        print("port right after kill:", sh(cli, UP))

        for i in range(20):
            time.sleep(2)
            state = sh(cli, UP)
            pid = sh(cli, "cat /opt/relay-pool/pool.pid 2>/dev/null || echo none")
            print(f"  +{(i + 1) * 2:>2}s  port={state}  pid={pid}")
            if state == "OPEN" and pid != old:
                print("  -> keeper restarted the relay as expected")
                break

        print("=== keeper log tail ===")
        print(sh(cli, "tail -6 /var/log/relay-keeper.log"))

        print("=== boot hook options ===")
        print(sh(cli, r"""
for f in /etc/rc.local /etc/init.d/rc.local /init /entrypoint.sh /start.sh; do
  [ -e "$f" ] && echo "  exists: $f"
done
echo "  pid1: $(tr '\0' ' ' < /proc/1/cmdline)"
"""))
    finally:
        cli.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
