# -*- coding: utf-8 -*-
"""Restart the relay after seeding accounts.json.

Why: storage is loaded once at process start. The account file was written
while the service was already running, so the in-memory account map is still
empty and /api/accounts returns {"items":[]}. A restart re-reads the file.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from remote_exec import connect, run  # noqa: E402

CMD = r"""
cd /opt/relay-pool
OLD=$(cat pool.pid 2>/dev/null || true)
echo "stopping pid=$OLD"
if [ -n "$OLD" ]; then kill "$OLD" 2>/dev/null || true; fi
for i in $(seq 1 20); do
  kill -0 "$OLD" 2>/dev/null || break
  sleep 0.25
done
rm -f pool.pid
echo 'starting...'
set -a; . /opt/relay-pool/.env.service; set +a
export HTTP_PROXY=http://127.0.0.1:7890 HTTPS_PROXY=http://127.0.0.1:7890
export NO_PROXY=127.0.0.1,localhost PYTHONIOENCODING=utf-8
unset SSL_CERT_FILE SSL_CERT_DIR
: > /var/log/relay-pool.log
setsid nohup .venv/bin/python -m uvicorn main:app --host 127.0.0.1 --port 38651 --log-level info \
  >> /var/log/relay-pool.log 2>&1 < /dev/null &
echo $! > pool.pid
NEW=$(cat pool.pid)
echo "new pid=$NEW"
for i in $(seq 1 40); do
  if grep -q 'Application startup complete' /var/log/relay-pool.log 2>/dev/null; then
    echo "startup complete after $((i*250))ms"; break
  fi
  sleep 0.25
done
echo '=== accounts visible now ==='
cat > /tmp/p3.py <<'PY'
import json, urllib.request
key = open("/tmp/.probe_key", encoding="utf-8").read().strip()
op = urllib.request.build_opener(urllib.request.ProxyHandler({}))
req = urllib.request.Request("http://127.0.0.1:38651/api/accounts")
req.add_header("Authorization", "Bearer " + key)
with op.open(req, timeout=20) as r:
    items = json.loads(r.read().decode())["items"]
print("count:", len(items))
for a in items:
    print("  ", a.get("email"), "quota=", a.get("quota"), "type=", a.get("type"), "status=", a.get("status"))
PY
.venv/bin/python /tmp/p3.py
rm -f /tmp/p3.py
"""


def main() -> int:
    key = (Path.home() / ".dsh" / "chatgpt2api-image" / "admin-key").read_text("utf-8").strip()
    cli = connect()
    try:
        sftp = cli.open_sftp()
        with sftp.open("/tmp/.probe_key", "w") as fh:
            fh.write(key.encode())
        sftp.close()
        return run(cli, CMD, timeout=180)
    finally:
        cli.exec_command("rm -f /tmp/.probe_key")
        cli.close()


if __name__ == "__main__":
    raise SystemExit(main())
