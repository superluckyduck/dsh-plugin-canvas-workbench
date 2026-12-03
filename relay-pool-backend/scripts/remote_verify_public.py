# -*- coding: utf-8 -*-
"""Verify the public HTTPS front-end from the local machine.

The server shell exports HTTP(S)_PROXY, which hijacks every request to
127.0.0.1 and answers 502. All checks here disable proxies explicitly.
"""
from __future__ import annotations

import ssl
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from remote_exec import connect, run  # noqa: E402

LOCAL = r"""
echo '=== nginx listening? ==='
/opt/relay-pool/.venv/bin/python - <<'PY'
import socket
for p in (80, 443):
    s = socket.socket(); s.settimeout(1)
    print(f"  {p}: {'OPEN' if s.connect_ex(('127.0.0.1', p)) == 0 else 'closed'}")
    s.close()
PY
echo '=== through nginx with auth ==='
curl -sS -k --noproxy '*' -u relayadmin:Rl9xT5mKv2pQ -o /dev/null -w '  / -> %{http_code}\n' -m 10 https://127.0.0.1/ || echo '  / failed'
curl -sS -k --noproxy '*' -u relayadmin:Rl9xT5mKv2pQ -o /dev/null -w '  /api/accounts (401 expected, needs relay key) -> %{http_code}\n' -m 10 https://127.0.0.1/api/accounts || true
curl -sS -k --noproxy '*' -o /dev/null -w '  no auth -> %{http_code} (401 expected)\n' -m 10 https://127.0.0.1/ || true
"""


def public_check() -> None:
    host = "eizq1497375.bohrium.tech"
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    opener = urllib.request.build_opener(
        urllib.request.ProxyHandler({}),
        urllib.request.HTTPSHandler(context=ctx),
    )

    import base64

    def call(url: str, auth: bool) -> str:
        req = urllib.request.Request(url)
        if auth:
            token = base64.b64encode(b"relayadmin:Rl9xT5mKv2pQ").decode()
            req.add_header("Authorization", "Basic " + token)
        try:
            with opener.open(req, timeout=15) as r:
                return f"{r.status} ({len(r.read())} bytes)"
        except urllib.error.HTTPError as e:
            return f"HTTP {e.code}"
        except Exception as e:
            return f"{type(e).__name__}: {str(e)[:100]}"

    print("=== public reachability (from this PC, no proxy) ===")
    print("  https://%s/          ->" % host, call(f"https://{host}/", True))
    print("  http://%s/ (redirect)->" % host, call(f"http://{host}/", True))
    print("  https://%s/ no auth  ->" % host, call(f"https://{host}/", False))


def main() -> int:
    cli = connect()
    try:
        code = run(cli, LOCAL, timeout=120)
    finally:
        cli.close()
    public_check()
    return code


if __name__ == "__main__":
    raise SystemExit(main())
