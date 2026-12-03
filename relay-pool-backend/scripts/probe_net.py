# -*- coding: utf-8 -*-
"""One-shot remote command via the project's SSH runner.

Why a file: PowerShell mangles `$` and quotes inside complex bash when passed
through argv, which already broke two probes. Keeping the script in python
means the bash text is sent verbatim.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from remote_exec import connect, run  # noqa: E402

CMD = r"""
echo '=== cloudflare reachable? ==='
curl -sS -o /dev/null -w 'cloudflare:%{http_code}\n' -m 8 https://www.cloudflare.com/ 2>/dev/null
echo '=== routes ==='
ip route | head -5
echo '=== installed tunnel tools ==='
FOUND=0
for t in frpc frps gost v2ray xray ss-server cloudflared wg nginx; do
  if command -v "$t" >/dev/null 2>&1; then
    echo "have $t: $(command -v $t)"
    FOUND=1
  fi
done
if [ "$FOUND" = "0" ]; then echo 'none installed'; fi
echo '=== systemd available? ==='
(command -v systemctl >/dev/null 2>&1 && echo yes || echo no)
echo '=== container? ==='
if [ -f /.dockerenv ]; then echo 'docker container'; else echo 'not docker'; fi
echo '=== public listen allowed (port 8080 self-probe) ==='
python3 -c "
import socket
s=socket.socket(); s.bind(('0.0.0.0',8080)); s.listen(1); print('bind 0.0.0.0:8080 OK'); s.close()
"
"""


def main() -> int:
    cli = connect()
    try:
        return run(cli, CMD, timeout=120)
    finally:
        cli.close()


if __name__ == "__main__":
    raise SystemExit(main())
