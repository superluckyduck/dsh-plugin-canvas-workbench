# -*- coding: utf-8 -*-
"""Expose the remote relay on a public HTTPS URL via an existing domain.

Preferred path: Cloudflare Tunnel bound to a hostname the user owns. This avoids
opening inbound firewall ports (and this host has no systemd to manage one).
Falls back to reporting what is needed if no token/domain is available.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from remote_exec import connect, run  # noqa: E402

# Check: is there already a cloudflared config or a token, and which ports are
# reachable from outside (we cannot test inbound from here, but we can see
# whether nginx is already configured).
CMD = r"""
echo '=== cloudflared version ==='
cloudflared --version 2>&1 | head -2
echo '=== existing cloudflared config ==='
ls -la /etc/cloudflared/ 2>/dev/null || echo 'no /etc/cloudflared'
ls -la /root/.cloudflared/ 2>/dev/null || echo 'no /root/.cloudflared'
echo '=== nginx config ==='
ls /etc/nginx/sites-enabled/ 2>/dev/null || echo 'no sites-enabled'
echo '=== listening sockets (via python, ss is blind here) ==='
python3 - <<'PY'
import socket
for p in (80, 443, 38651, 8080):
    s = socket.socket()
    s.settimeout(0.5)
    r = s.connect_ex(("127.0.0.1", p))
    print(f"  port {p}: {'OPEN' if r == 0 else 'closed'}")
    s.close()
PY
echo '=== public IP as seen from the internet (via proxy egress) ==='
HTTP_PROXY=http://127.0.0.1:7890 HTTPS_PROXY=http://127.0.0.1:7890 curl -sS -m 12 https://ifconfig.me 2>/dev/null; echo
echo '=== hostname resolution ==='
getent hosts eizq1497375.bohrium.tech || echo 'no local resolution'
echo '=== inbound 80/443 reachable from outside? (test from a public checker) ==='
python3 - <<'PY'
import json, urllib.request
op = urllib.request.build_opener(urllib.request.ProxyHandler({}))
try:
    req = urllib.request.Request("https://bohrium.tech", headers={"User-Agent": "curl/8"})
    with op.open(req, timeout=10) as r:
        print("  bohrium.tech reachable:", r.status)
except Exception as e:
    print("  bohrium.tech:", type(e).__name__, str(e)[:120])
PY
"""


def main() -> int:
    cli = connect()
    try:
        return run(cli, CMD, timeout=150)
    finally:
        cli.close()


if __name__ == "__main__":
    raise SystemExit(main())
