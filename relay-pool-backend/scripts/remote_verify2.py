# -*- coding: utf-8 -*-
"""Verify the remote relay using the host's own python, bypassing curl entirely.

Why: `curl --noproxy '*'` still returns 502 on this box (the value of the
--noproxy option is being mis-parsed because "*" reaches the shell after
word-splitting), and two consecutive calls truncated output. urllib with an
explicitly disabled proxy is unambiguous and returns real bodies.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from remote_exec import connect, run  # noqa: E402

REMOTE_CHECK = r"""
cd /opt/relay-pool
KEY=$(cat /tmp/.probe_key)
.venv/bin/python - <<'PY'
import json, os, urllib.request
key = open("/tmp/.probe_key", encoding="utf-8").read().strip()
# Explicitly neutralise proxies: this box exports HTTP(S)_PROXY, and without
# this the request is hijacked and answered 502 by the proxy.
opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

def call(path, auth=False):
    req = urllib.request.Request("http://127.0.0.1:38651" + path)
    if auth:
        req.add_header("Authorization", "Bearer " + key)
    try:
        with opener.open(req, timeout=25) as r:
            body = r.read(1200).decode("utf-8", "replace")
            print(f"{path} -> {r.status} {body[:500]}")
    except Exception as e:
        print(f"{path} -> ERR {type(e).__name__}: {str(e)[:200]}")

call("/")
call("/api/accounts", auth=True)
call("/v1/models", auth=True)
call("/accounts/", auth=False)
PY
rm -f /tmp/.probe_key
"""


def main() -> int:
    key = (Path.home() / ".dsh" / "chatgpt2api-image" / "admin-key").read_text("utf-8").strip()
    cli = connect()
    try:
        sftp = cli.open_sftp()
        with sftp.open("/tmp/.probe_key", "w") as fh:
            fh.write(key.encode())
        sftp.chmod("/tmp/.probe_key", 0o600)
        sftp.close()
        return run(cli, REMOTE_CHECK, timeout=120)
    finally:
        cli.close()


if __name__ == "__main__":
    raise SystemExit(main())
