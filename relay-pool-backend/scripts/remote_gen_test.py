# -*- coding: utf-8 -*-
"""End-to-end proof on the remote relay: refresh quota, then generate an image.

Success criteria: an account's quota drops and /v1/images/generations returns
real b64 bytes. That is the only check that exercises account -> GB proxy ->
OpenAI -> image.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from remote_exec import connect, run  # noqa: E402

GEN = r"""
cd /opt/relay-pool
cat > /tmp/gen_test.py <<'PY'
import json, time, urllib.request

key = open("/tmp/.probe_key", encoding="utf-8").read().strip()
op = urllib.request.build_opener(urllib.request.ProxyHandler({}))

def api(path, data=None, timeout=300):
    req = urllib.request.Request(
        "http://127.0.0.1:38651" + path,
        data=json.dumps(data).encode() if data is not None else None,
        method="POST" if data is not None else "GET",
    )
    req.add_header("Authorization", "Bearer " + key)
    req.add_header("Content-Type", "application/json")
    try:
        with op.open(req, timeout=timeout) as r:
            return r.status, json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")[:500]

def show(tag):
    _, d = api("/api/accounts")
    print(f"--- {tag} ---")
    for a in d["items"]:
        print("  ", a.get("email"), "quota=", a.get("quota"), "status=", a.get("status"),
              "ok=", a.get("success"), "fail=", a.get("fail"))

show("before")

# 1) refresh live quota through the GB proxy
tokens = [a["access_token"] for a in api("/api/accounts")[1]["items"] if a.get("access_token")]
st, d = api("/api/accounts/refresh", {"access_tokens": tokens})
print("refresh accepted:", st, d if isinstance(d, str) else d.get("progress_id"))
pid = d.get("progress_id") if isinstance(d, dict) else None
if pid:
    for i in range(60):
        time.sleep(2)
        _, p = api(f"/api/accounts/refresh/progress/{pid}")
        if not isinstance(p, dict):
            print("  progress err", p); break
        if p.get("done"):
            print("  done processed=", p.get("processed"), "total_quota=", p.get("total_quota"))
            break
        if i % 3 == 0:
            print("  processed", p.get("processed"), "/", p.get("total"))

show("after refresh")

# 2) real generation
for model in ("gpt-image-2",):
    t0 = time.time()
    st, d = api("/v1/images/generations", {
        "model": model,
        "prompt": "a red apple on a white table, photorealistic, soft light",
        "n": 1, "size": "1024x1024",
    })
    if isinstance(d, dict):
        item = (d.get("data") or [{}])[0]
        n = len(item.get("b64_json") or "")
        print(f"GEN {model}: HTTP {st} {time.time()-t0:.1f}s b64_bytes={n} url={bool(item.get('url'))}")
    else:
        print(f"GEN {model}: HTTP {st} {time.time()-t0:.1f}s body={d}")

show("after generation")
PY
.venv/bin/python /tmp/gen_test.py 2>&1 | tail -45
rm -f /tmp/gen_test.py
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
        code = run(cli, GEN, timeout=600)
        cli.exec_command("rm -f /tmp/.probe_key")
        return code
    finally:
        cli.close()


if __name__ == "__main__":
    raise SystemExit(main())
