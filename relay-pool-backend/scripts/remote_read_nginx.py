# -*- coding: utf-8 -*-
"""Read the live edgeever.conf and its upstream so a /relay/ location can be added
without disturbing the existing site.

Also check whether the upstream (127.0.0.1:8787) is alive, because a reload must
not break a running dependent service.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from remote_exec import connect, run  # noqa: E402

CMD = r"""
echo '=== /etc/nginx/conf.d/edgeever.conf ==='
cat /etc/nginx/conf.d/edgeever.conf
echo
echo '=== other active conf.d files ==='
ls -l /etc/nginx/conf.d/
echo
echo '=== sites-enabled ==='
ls -l /etc/nginx/sites-enabled/ 2>/dev/null || echo none
echo
echo '=== upstream 8787 alive? ==='
/opt/relay-pool/.venv/bin/python -c "import socket;s=socket.socket();s.settimeout(1);print('  8787 ->', 'OPEN' if s.connect_ex(('127.0.0.1',8787))==0 else 'closed');s.close()"
echo '=== current 50001 response ==='
curl -sS --noproxy '*' -o /dev/null -w '  50001 / -> %{http_code}\n' -m 8 http://127.0.0.1:50001/
"""


def main() -> int:
    cli = connect()
    try:
        return run(cli, CMD, timeout=120)
    finally:
        cli.close()


if __name__ == "__main__":
    raise SystemExit(main())
