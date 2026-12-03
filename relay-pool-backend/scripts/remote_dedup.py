# -*- coding: utf-8 -*-
"""Kill only the orphaned uvicorn (ppid=1) so supervisord's instance can bind.

PID 240441 has ppid 1: the keeper that spawned it is gone, nothing supervises it.
PID 240582 is supervisord's child and must survive. Verify by PID, never by name.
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


ORPHAN_OF = (
    "for pid in $(ls /proc | grep -E '^[0-9]+$'); do "
    "cmd=$(tr '\\0' ' ' < /proc/$pid/cmdline 2>/dev/null); "
    "case \"$cmd\" in *uvicorn*main:app*) "
    "ppid=$(awk '{print $4}' /proc/$pid/stat 2>/dev/null); "
    "echo \"$pid $ppid\";; esac; done"
)


def main() -> int:
    cli = connect()
    try:
        raw = sh(cli, ORPHAN_OF)
        pairs = []
        for line in raw.splitlines():
            parts = line.split()
            if len(parts) == 2 and parts[0].isdigit() and parts[1].isdigit():
                pairs.append((parts[0], parts[1]))
        print("uvicorn processes (pid ppid):", pairs)

        orphans = [p for p, parent in pairs if parent == "1"]
        owned = [p for p, parent in pairs if parent not in ("1",)]
        print("orphans to kill:", orphans, "| supervised:", owned)

        for pid in orphans:
            print(f"  kill {pid}:", sh(cli, f"kill {pid} 2>&1; echo done"))

        for i in range(15):
            time.sleep(2)
            status = sh(cli, "supervisorctl status relay-pool 2>/dev/null")
            up = sh(cli, "/opt/relay-pool/.venv/bin/python -c \"import socket;s=socket.socket();"
                           "s.settimeout(1);print('OPEN' if s.connect_ex(('127.0.0.1',38651))==0 else 'closed')\"")
            print(f"  +{(i + 1) * 2:>2}s status={status} port={up}")
            if "RUNNING" in status and up == "OPEN":
                break

        print("=== final process list ===")
        print(sh(cli, ORPHAN_OF))
        print("=== supervisor status ===")
        print(sh(cli, "supervisorctl status 2>&1 | head -10"))
        return 0
    finally:
        cli.close()


if __name__ == "__main__":
    raise SystemExit(main())
