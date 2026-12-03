# -*- coding: utf-8 -*-
"""Confirm the bearer key authenticates through nginx on both API prefixes."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from remote_exec import connect, run  # noqa: E402

CMD = r"""
cd /opt/relay-pool
KEY=$(grep '^CHATGPT2API_AUTH_KEY=' .env.service | cut -d= -f2-)
echo "key length: ${#KEY}"
for path in /relay/api/accounts /relay/v1/models /relay/api/settings; do
  code=$(curl -sS --noproxy '*' -H "Authorization: Bearer $KEY" -o /tmp/out.json -w '%{http_code}' -m 15 "http://127.0.0.1:50001$path")
  echo "  $path -> $code  $(head -c 80 /tmp/out.json)"
done
rm -f /tmp/out.json
echo '=== without bearer (should be 401) ==='
curl -sS --noproxy '*' -o /dev/null -w '  /relay/api/accounts no-key -> %{http_code}\n' -m 10 http://127.0.0.1:50001/relay/api/accounts
curl -sS --noproxy '*' -o /dev/null -w '  /relay/v1/models   no-key -> %{http_code}\n' -m 10 http://127.0.0.1:50001/relay/v1/models
"""


def main() -> int:
    cli = connect()
    try:
        return run(cli, CMD, timeout=120)
    finally:
        cli.close()


if __name__ == "__main__":
    raise SystemExit(main())
