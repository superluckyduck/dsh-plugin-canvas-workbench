# -*- coding: utf-8 -*-
"""Check why the remote relay sees zero accounts after seeding accounts.json.

Hypotheses: (a) the running process keeps an in-memory cache loaded at boot,
(b) the file on disk is not where the service reads from, (c) format mismatch.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from remote_exec import connect, run  # noqa: E402

CMD = r"""
cd /opt/relay-pool
echo '=== file on disk ==='
ls -l data/ 2>/dev/null
echo '--- head of accounts.json ---'
head -c 220 data/accounts.json 2>/dev/null; echo
echo '--- email fields ---'
grep -o '"email": *"[^"]*"' data/accounts.json 2>/dev/null | head
echo '=== service process cwd ==='
PID=$(cat pool.pid 2>/dev/null); echo "pid=$PID"
ls -l /proc/$PID/cwd 2>/dev/null
echo '=== what path did it log at boot? ==='
grep -i 'json storage' /var/log/relay-pool.log | tail -3
echo '=== direct API read ==='
cat > /tmp/probe2.py <<'PY'
import json, urllib.request
key = open("/tmp/.probe_key", encoding="utf-8").read().strip()
op = urllib.request.build_opener(urllib.request.ProxyHandler({}))
req = urllib.request.Request("http://127.0.0.1:38651/api/accounts")
req.add_header("Authorization", "Bearer " + key)
with op.open(req, timeout=20) as r:
    raw = r.read().decode()
print("raw:", raw[:300])
PY
.venv/bin/python /tmp/probe2.py
rm -f /tmp/probe2.py
"""


def main() -> int:
    key = (Path.home() / ".dsh" / "chatgpt2api-image" / "admin-key").read_text("utf-8").strip()
    cli = connect()
    try:
        sftp = cli.open_sftp()
        with sftp.open("/tmp/.probe_key", "w") as fh:
            fh.write(key.encode())
        sftp.close()
        return run(cli, CMD, timeout=120)
    finally:
        cli.exec_command("rm -f /tmp/.probe_key")
        cli.close()


if __name__ == "__main__":
    raise SystemExit(main())
