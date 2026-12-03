# -*- coding: utf-8 -*-
"""End-to-end verification of the remote relay.

Key trap this file guards against: the shell exports HTTP_PROXY, so `curl
http://127.0.0.1:...` gets hijacked and returns 502 from the proxy instead of
hitting uvicorn. Every local call needs --noproxy '*'.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from remote_exec import connect, run  # noqa: E402


def main() -> int:
    action = sys.argv[1] if len(sys.argv) > 1 else "probe"
    key = (Path.home() / ".dsh" / "chatgpt2api-image" / "admin-key").read_text("utf-8").strip()

    if action == "probe":
        cmd = r"""
NC="--noproxy *"
echo '=== local health ==='
curl -sS $NC -o /dev/null -w 'root:%{http_code}\n' -m 8 http://127.0.0.1:38651/ 2>&1
curl -sS $NC -o /dev/null -w 'accounts:%{http_code}\n' -m 8 http://127.0.0.1:38651/api/accounts 2>&1
curl -sS $NC -o /dev/null -w 'webui:%{http_code}\n' -m 8 http://127.0.0.1:38651/accounts/ 2>&1
echo '=== listeners (via /proc, ss is unusable in this container) ==='
python3 - <<'PY'
import socket
for p in (38651,):
    s = socket.socket(); s.settimeout(2)
    try:
        s.connect(("127.0.0.1", p)); print(f"port {p}: OPEN")
    except Exception as e:
        print(f"port {p}: {e}")
    finally:
        s.close()
PY
"""
        cli = connect()
        try:
            return run(cli, cmd, timeout=60)
        finally:
            cli.close()

    # authenticated checks need the key; send it via a temp file, not argv
    cli = connect()
    try:
        sftp = cli.open_sftp()
        with sftp.open("/tmp/.probe_key", "w") as fh:
            fh.write(key.encode())
        sftp.chmod("/tmp/.probe_key", 0o600)
        sftp.close()
        cmd = r"""
K=$(cat /tmp/.probe_key)
NC="--noproxy *"
echo '=== /api/accounts ==='
curl -sS $NC -m 15 -H "Authorization: Bearer $K" http://127.0.0.1:38651/api/accounts 2>&1 | head -c 400; echo
echo '=== /v1/models ==='
curl -sS $NC -m 15 -H "Authorization: Bearer $K" http://127.0.0.1:38651/v1/models 2>&1 | head -c 600; echo
rm -f /tmp/.probe_key
"""
        return run(cli, cmd, timeout=90)
    finally:
        cli.close()


if __name__ == "__main__":
    raise SystemExit(main())
