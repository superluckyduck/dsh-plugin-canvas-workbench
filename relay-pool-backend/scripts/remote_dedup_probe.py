# -*- coding: utf-8 -*-
"""Deduplicate: only the supervisord-owned uvicorn may survive.

Two PIDs are listening on 38651 (old keeper's 240441 and supervisor's 240552).
Find the PID that supervisord actually owns and kill the orphan by exact PID.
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


def main() -> int:
    cli = connect()
    try:
        print("=== supervisor view ===")
        print(sh(cli, "supervisorctl status relay-pool"))

        print("=== who owns the socket (via /proc, no ss) ===")
        print(sh(cli, r"""
for pid in $(ls /proc | grep -E '^[0-9]+$'); do
  cmd=$(tr '\0' ' ' < /proc/$pid/cmdline 2>/dev/null)
  case "$cmd" in
    *uvicorn*main:app*) echo "  pid=$pid ppid=$(awk '{print $4}' /proc/$pid/stat 2>/dev/null) cmd=${cmd:0:70}";;
  esac
done
"""))

        print("=== supervisor's child pids ===")
        print(sh(cli, "cat /var/run/supervisor.sock >/dev/null 2>&1; ls -1 /proc/*/task 2>/dev/null | head -0; "
                      "supervisorctl pid relay-pool"))
        return 0
    finally:
        cli.close()


if __name__ == "__main__":
    raise SystemExit(main())
