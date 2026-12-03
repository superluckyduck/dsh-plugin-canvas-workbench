# -*- coding: utf-8 -*-
"""Re-run the auth matrix with correct shell quoting.

The previous attempt passed "-H 'Authorization: Bearer $KEY'" through a variable,
so the quotes became literal and curl saw "Bearer" as a hostname. Building the
argument properly fixes it.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from remote_exec import connect, run  # noqa: E402

CMD = r"""
KEY=$(grep '^CHATGPT2API_AUTH_KEY=' /opt/relay-pool/.env.service | cut -d= -f2-)
echo "key length: ${#KEY}"
B="http://127.0.0.1:50001"

echo '=== auth matrix ==='
c1=$(curl -sS --noproxy '*' -o /dev/null -w '%{http_code}' -m 15 "$B/relay/")
echo "  /relay/                 noauth  -> $c1 (401 expected)"
c2=$(curl -sS --noproxy '*' -u relayadmin:Rl9xT5mKv2pQ -o /dev/null -w '%{http_code}' -m 15 "$B/relay/")
echo "  /relay/                 basic   -> $c2 (200 expected)"
c3=$(curl -sS --noproxy '*' -o /dev/null -w '%{http_code}' -m 15 "$B/relay/accounts/")
echo "  /relay/accounts/        noauth  -> $c3 (401 expected)"
c4=$(curl -sS --noproxy '*' -H "Authorization: Bearer $KEY" -o /tmp/o.json -w '%{http_code}' -m 15 "$B/relay/api/accounts")
echo "  /relay/api/accounts     bearer  -> $c4  $(head -c 70 /tmp/o.json)"
c5=$(curl -sS --noproxy '*' -o /dev/null -w '%{http_code}' -m 15 "$B/relay/api/accounts")
echo "  /relay/api/accounts     noauth  -> $c5 (401 expected)"
c6=$(curl -sS --noproxy '*' -H "Authorization: Bearer $KEY" -o /tmp/m.json -w '%{http_code}' -m 15 "$B/relay/v1/models")
echo "  /relay/v1/models        bearer  -> $c6  models=$(grep -o '\"id\"' /tmp/m.json | wc -l)"
c7=$(curl -sS --noproxy '*' -u relayadmin:Rl9xT5mKv2pQ -o /dev/null -w '%{http_code}' -m 15 "$B/relay/_next/static/chunks/webpack-c7d6c51282658cf2.js")
echo "  static asset            basic   -> $c7 (200 expected)"
rm -f /tmp/o.json /tmp/m.json
echo '=== existing sites ==='
for p in / /zishi/ /huanzhuang/; do curl -sS --noproxy '*' -o /dev/null -w "  $p -> %{http_code}\n" -m 10 "$B$p"; done
"""


def main() -> int:
    cli = connect()
    try:
        return run(cli, CMD, timeout=150)
    finally:
        cli.close()


if __name__ == "__main__":
    raise SystemExit(main())
