# -*- coding: utf-8 -*-
"""Identify what currently owns the only reachable port (50001).

The nginx error log showed historic traffic for lucky996.online hitting
127.0.0.1:8787 through 50001. We must know whether that listener is still live
before reusing the port, and whether it belongs to the user.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from remote_exec import connect, run  # noqa: E402

CMD = r"""
echo '=== who listens on 50001 / 8787 ==='
for p in 50001 8787 80 443; do
  /opt/relay-pool/.venv/bin/python -c "
import socket,sys
s=socket.socket(); s.settimeout(1)
port=int('$p')
print(f'  {port}: ' + ('OPEN' if s.connect_ex(('127.0.0.1',port))==0 else 'closed'))
s.close()"
done
echo '=== processes with those ports (via /proc) ==='
for pid in $(ls /proc | grep -E '^[0-9]+$'); do
  cmd=$(tr '\0' ' ' < /proc/$pid/cmdline 2>/dev/null)
  case "$cmd" in
    *50001*|*8787*|*uvicorn*|*nginx*) echo "  pid=$pid cmd=${cmd:0:140}";;
  esac
done
echo '=== nginx site configs that mention 50001 ==='
grep -rn "50001" /etc/nginx/ 2>/dev/null | head -5 || echo 'none'
echo '=== full nginx server_name/listen map ==='
grep -rhnE "listen|server_name" /etc/nginx/sites-enabled/ /etc/nginx/conf.d/ 2>/dev/null | head -20
"""


def main() -> int:
    cli = connect()
    try:
        return run(cli, CMD, timeout=120)
    finally:
        cli.close()


if __name__ == "__main__":
    raise SystemExit(main())
