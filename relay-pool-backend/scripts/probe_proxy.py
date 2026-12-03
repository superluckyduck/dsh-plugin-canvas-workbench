# -*- coding: utf-8 -*-
"""Verify the remote loopback proxy (127.0.0.1:7890) actually egresses to OpenAI.

Why this file: plain `curl https://chatgpt.com` from the server returns 000
because the proxy is loopback-only and NOT in the environment. Every outbound
test must pass --proxy explicitly, which is why the first probe looked like a
total blackout.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from remote_exec import connect, run  # noqa: E402

PROXY = "http://127.0.0.1:7890"

CMD = f"""
P={PROXY}
echo '=== proxy listener ==='
(ss -lntp 2>/dev/null | grep 7890 || echo 'NOT LISTENING')
echo '=== egress ip via proxy ==='
curl -sS -x $P -m 15 https://api.ipify.org 2>&1; echo
echo '=== country via proxy ==='
curl -sS -x $P -m 15 https://ipinfo.io/json 2>/dev/null | head -20
echo '=== OpenAI via proxy ==='
for u in https://chatgpt.com/ https://api.openai.com/v1/models https://auth.openai.com/.well-known/openid-configuration; do
  code=$(curl -sS -x $P -o /dev/null -w '%{{http_code}}' -m 15 "$u" 2>/dev/null)
  echo "$code  $u"
done
echo '=== timing (buffered per-response) ==='
curl -sS -x $P -o /dev/null -w 'chatgpt total=%{{time_total}}s\n' -m 20 https://chatgpt.com/ 2>/dev/null
"""


def main() -> int:
    cli = connect()
    try:
        return run(cli, CMD, timeout=150)
    finally:
        cli.close()


if __name__ == "__main__":
    raise SystemExit(main())
