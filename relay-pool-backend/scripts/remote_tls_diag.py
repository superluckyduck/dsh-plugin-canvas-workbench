# -*- coding: utf-8 -*-
"""Work out why the public hostname fails TLS while 127.0.0.1 works.

Likely cause: Bohrium's platform edge terminates :443 for the shared hostname and
forwards elsewhere, so our nginx never sees the handshake. Verify by comparing
what the public IP answers on 443 vs 80, and by asking the server to connect to
its own public hostname both directly and through the GB proxy.
"""
from __future__ import annotations

import socket
import ssl
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from remote_exec import connect, run  # noqa: E402

LOCAL_STYLE = r"""
echo '=== from the server, connect to its OWN public hostname ==='
/opt/relay-pool/.venv/bin/python - <<'PY'
import socket, ssl
host = "eizq1497375.bohrium.tech"

def tls(port, label):
    try:
        ctx = ssl._create_unverified_context()
        s = socket.create_connection((host, port), timeout=8)
        ss = ctx.wrap_socket(s, server_hostname=host)
        cert = ss.getpeercert()
        subj = dict(x[0] for x in cert.get("subject", []))
        print(f"  {label} :{port} TLS OK subject={subj.get('commonName')} version={ss.version()}")
        ss.close()
    except Exception as e:
        print(f"  {label} :{port} -> {type(e).__name__}: {str(e)[:120]}")

tls(443, "public-hostname")
PY
echo '=== what does the raw 443 socket say (no TLS)? ==='
/opt/relay-pool/.venv/bin/python - <<'PY'
import socket
for host, label in (("eizq1497375.bohrium.tech", "dns-name"), ("47.92.73.247", "public-ip")):
    try:
        s = socket.create_connection((host, 443), timeout=6)
        s.settimeout(4)
        s.sendall(b"GET / HTTP/1.0\r\nHost: x\r\n\r\n")
        data = s.recv(200)
        print(f"  {label} plain-text reply: {data[:80]!r}")
        s.close()
    except Exception as e:
        print(f"  {label}: {type(e).__name__}: {str(e)[:100]}")
PY
echo '=== nginx access log for external hits ==='
tail -5 /var/log/nginx/access.log 2>/dev/null || echo 'no access log'
"""


def main() -> int:
    cli = connect()
    try:
        code = run(cli, LOCAL_STYLE, timeout=120)
    finally:
        cli.close()

    print("=== from this PC: raw TLS to public IP vs hostname ===")
    for host in ("eizq1497375.bohrium.tech", "47.92.73.247"):
        for port in (80, 443):
            try:
                s = socket.create_connection((host, port), timeout=8)
                print(f"  {host}:{port} TCP OK")
                if port == 443:
                    ctx = ssl._create_unverified_context()
                    try:
                        ss = ctx.wrap_socket(s, server_hostname=host)
                        print(f"    TLS version={ss.version()} cert_cn="
                              f"{dict(x[0] for x in ss.getpeercert().get('subject', [])).get('commonName')}")
                        ss.close()
                    except Exception as e:
                        print(f"    TLS FAIL {type(e).__name__}: {str(e)[:100]}")
                        s.close()
                else:
                    s.close()
            except Exception as e:
                print(f"  {host}:{port} -> {type(e).__name__}: {str(e)[:80]}")
    return code


if __name__ == "__main__":
    raise SystemExit(main())
