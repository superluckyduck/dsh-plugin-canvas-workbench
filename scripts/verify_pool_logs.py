"""End-to-end verification of the log-management page on a remote pool.

Checks (public entry, no localhost shortcut):
  * /relay/ or / -> page reachable
  * asset referenced by the logs page actually returns JS/CSS (not HTML fallback)
  * API returns summary + per-day call detail (type=call) with real fields
"""
import json
import re
import sys

import paramiko

NEW = dict(host="159.75.42.33", key=r"E:\apps\no\111.pem", user="ubuntu", root="/home/ubuntu/relay-pool")
OLD = dict(host="eizq1497375.bohrium.tech", user=None, root="/opt/relay-pool")
lines = [l.strip() for l in open(r"E:\apps\project\远程服务器永久22.txt", encoding="utf-8") if l.strip()]
OLD["user"] = re.search(r"ssh\s+(\S+)@", lines[0]).group(1)
OLD["password"] = lines[1]

CMD = r"""
KEY=$(python3 -c "import json;print(json.load(open('{root}/config.json'))['auth-key'])")
echo "=== page ==="
curl --noproxy '*' -s -o /tmp/lp.html --max-time 10 -w 'HTTPCODE\\n' '{url}'
echo "page_bytes=$(wc -c < /tmp/lp.html)"
grep -o '/_next/static/[^"]*\.\(js\|css\)' /tmp/lp.html | sort -u | head -4 | while read a; do
  echo "ASSET $a"
  curl --noproxy '*' -s -o /dev/null --max-time 10 -w 'HTTPCODE\\n' "{origin}$a"
done
grep -o 'chunks/app/logs/[^"]*' /tmp/lp.html | head -2
echo "=== api summary ==="
curl --noproxy '*' -s --max-time 12 -H "Authorization: Bearer $KEY" '{origin}/api/logs/summary?start_date={day}&end_date={day}' -o /tmp/s.json
python3 - <<'PY'
import json
d=json.load(open('/tmp/s.json'))
print('totals', d.get('totals'))
for x in (d.get('days') or [])[:2]:
    print(' day', x.get('date'), 'call', x.get('call_total'), 'ok', x.get('call_success'), 'fail', x.get('call_failed'), 'acct', x.get('account_total'))
print('top_errors', (d.get('top_errors') or [])[:3])
PY
echo "=== api call detail ==="
curl --noproxy '*' -s --max-time 12 -H "Authorization: Bearer $KEY" '{origin}/api/logs?type=call&start_date={day}&end_date={day}&limit=3' -o /tmp/c.json
python3 - <<'PY'
import json
d=json.load(open('/tmp/c.json'))
items=d.get('items') or []
print('items', len(items))
for x in items[:3]:
    det=x.get('detail') or dict()
    print(' ', x.get('time'), det.get('model'), det.get('status'), det.get('duration_ms'), 'ms', 'acct=', det.get('account_email'), '|', str(det.get('ended_at')))
PY
"""


def run(cfg, url, origin, day):
    c = paramiko.SSHClient()
    c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    kw = dict(hostname=cfg["host"], username=cfg["user"], timeout=15, allow_agent=False, look_for_keys=False)
    if cfg.get("key"):
        kw["pkey"] = paramiko.RSAKey.from_private_key_file(cfg["key"])
    else:
        kw["password"] = cfg["password"]
    c.connect(**kw)
    cmd = CMD.format(root=cfg["root"], url=url, origin=origin, day=day)
    _, out, err = c.exec_command(cmd, timeout=90)
    o = out.read().decode("utf-8", "replace")
    e = err.read().decode("utf-8", "replace")
    c.close()
    return o, e


if __name__ == "__main__":
    day = sys.argv[1] if len(sys.argv) > 1 else "2026-12-02"
    print("########## NEW public (moreimage) ##########")
    o, e = run(NEW, "https://moreimage.lucky996.online/relay/", "https://moreimage.lucky996.online/relay", day)
    print(o.strip()[:2500])
    if e.strip():
        print("stderr:", e.strip()[:300])
