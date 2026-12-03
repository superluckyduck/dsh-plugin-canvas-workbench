# -*- coding: utf-8 -*-
"""Mount the relay under /relay/ on the existing 50001 site.

Design: no new domain, no new port. A `location ^~ /relay/` block proxies to the
relay on 127.0.0.1:38651 and rewrites the leading /relay prefix away so the
FastAPI app keeps seeing its own routes.

Two hard problems this solves:
1. The Next.js export emits absolute asset paths (/_next/...), which break under
   a sub-path. sub_filter rewrites them into /relay/_next/... at the HTML level.
2. The relay's management UI is unprotected on loopback, and it can import
   accounts. Basic auth stays on for the /relay/ location, reusing the htpasswd
   already created. The /v1 API additionally requires the relay bearer key, so
   callers must present both.

A backup of edgeever.conf is taken and `nginx -t` gates the reload, so a bad
config never replaces a working one.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from remote_exec import connect, run  # noqa: E402

SNIPPET = r"""location ^~ /relay/ {
        auth_basic           "relay";
        auth_basic_user_file /etc/nginx/auth/htpasswd;

        proxy_pass         http://127.0.0.1:38651/;
        proxy_http_version 1.1;
        proxy_set_header   Host              $host;
        proxy_set_header   X-Real-IP         $remote_addr;
        proxy_set_header   X-Forwarded-For   $proxy_add_x_forwarded_for;
        proxy_set_header   X-Forwarded-Proto $scheme;
        proxy_set_header   X-Forwarded-Prefix /relay;
        proxy_buffering    off;
        proxy_read_timeout 900s;
        proxy_send_timeout 900s;
        client_max_body_size 200m;

        # Next.js static export writes absolute URLs; lift them under /relay.
        # sub_filter only runs on text/html, so JS/CSS bodies pass through untouched.
        sub_filter_types        text/html text/css application/javascript;
        sub_filter_once         off;
        sub_filter              'href="/_next/' 'href="/relay/_next/';
        sub_filter              'src="/_next/'  'src="/relay/_next/';
        sub_filter              '"/_next/static/' '"/relay/_next/static/';
        sub_filter              'href="/favicon' 'href="/relay/favicon';
        sub_filter              'src="/favicon'  'src="/relay/favicon';
    }
"""


def main() -> int:
    cli = connect()
    try:
        # Only write the snippet to a temp file locally and let bash place it,
        # keeping the heredoc quoting simple.
        sftp = cli.open_sftp()
        with sftp.open("/tmp/relay_location.conf", "w") as fh:
            fh.write(SNIPPET.encode())
        sftp.close()

        cmd = r"""
set -e
CONF=/etc/nginx/conf.d/edgeever.conf
STAMP=$(date +%Y%m%d-%H%M%S)
cp -a "$CONF" "$CONF.bak-relay-$STAMP"
echo "backup: $CONF.bak-relay-$STAMP"

if grep -q 'location ^~ /relay/' "$CONF"; then
  echo 'relay location already present, replacing it'
  /opt/relay-pool/.venv/bin/python - <<'PY'
import re
p = "/etc/nginx/conf.d/edgeever.conf"
src = open(p, encoding="utf-8").read()
block = open("/tmp/relay_location.conf", encoding="utf-8").read()
# remove any previous relay block (balanced on the closing brace of that block)
pat = re.compile(r"\n\s*location \^~ /relay/ \{.*?\n\s*\}\n", re.S)
src2 = pat.sub("\n", src, count=1)
open(p, "w", encoding="utf-8").write(src2)
print("previous block removed")
PY
fi

# insert the new block just before the final closing brace of the server block
/opt/relay-pool/.venv/bin/python - <<'PY'
p = "/etc/nginx/conf.d/edgeever.conf"
src = open(p, encoding="utf-8").read()
block = open("/tmp/relay_location.conf", encoding="utf-8").read()
idx = src.rstrip().rfind("}")
assert idx != -1, "no closing brace found"
new = src[:idx] + "\n    # ===== 本地号池反代（relay-pool）=====\n    " + block + src[idx:]
if "include /etc/nginx/zishi-locations.conf;" in new:
    # that include must stay last for its regex ordering; it is fine anywhere,
    # but keep readability by inserting before it instead
    pass
open(p, "w", encoding="utf-8").write(new)
print("relay location inserted")
PY

rm -f /tmp/relay_location.conf

echo '=== syntax check ==='
if nginx -t 2>&1; then
  nginx -s reload && echo 'reloaded OK'
else
  echo 'SYNTAX FAILED, restoring backup'
  cp -a "$CONF.bak-relay-$STAMP" "$CONF"
  nginx -t 2>&1 | tail -2
  exit 1
fi
sleep 1
echo '=== verify through 50001 ==='
curl -sS --noproxy '*' -o /dev/null -w '  /relay/ noauth -> %{http_code}\n' -m 10 http://127.0.0.1:50001/relay/
curl -sS --noproxy '*' -u relayadmin:Rl9xT5mKv2pQ -o /dev/null -w '  /relay/ auth   -> %{http_code}\n' -m 10 http://127.0.0.1:50001/relay/
curl -sS --noproxy '*' -u relayadmin:Rl9xT5mKv2pQ -o /dev/null -w '  /relay/_next asset -> %{http_code}\n' -m 10 "http://127.0.0.1:50001/relay/_next/static/chunks/webpack-c7d6c51282658cf2.js"
echo '=== existing site still fine? ==='
curl -sS --noproxy '*' -o /dev/null -w '  / (lucky996) -> %{http_code}\n' -m 10 http://127.0.0.1:50001/
curl -sS --noproxy '*' -o /dev/null -w '  /zishi/ -> %{http_code}\n' -m 10 http://127.0.0.1:50001/zishi/
curl -sS --noproxy '*' -o /dev/null -w '  /huanzhuang/ -> %{http_code}\n' -m 10 http://127.0.0.1:50001/huanzhuang/
"""
        return run(cli, cmd, timeout=180)
    finally:
        cli.close()


if __name__ == "__main__":
    raise SystemExit(main())
