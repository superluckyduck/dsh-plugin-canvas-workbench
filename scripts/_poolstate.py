"""Read-only state probe of the relay pool on both remote servers.

Prints: host identity, relay-pool service status, listening ports, config.json
reviewed fields (no secrets), nginx location blocks mentioning relay/v1,
and a localhost health check of the pool itself.
"""
import json
import re

import paramiko

OLD = dict(host="eizq1497375.bohrium.tech", port=22)
NEW = dict(host="159.75.42.33", port=22, key=r"E:\apps\no\111.pem", user="ubuntu")

lines = [l.strip() for l in open(r"E:\apps\project\远程服务器永久22.txt", encoding="utf-8") if l.strip()]
OLD["user"] = re.search(r"ssh\s+(\S+)@", lines[0]).group(1)
OLD["password"] = lines[1]

REMOTE = r"""
echo "=== HOST ==="; hostname; cat /etc/os-release 2>/dev/null | head -2
echo "=== PID1 ==="; ps -o comm= -p 1
echo "=== SUPERVISOR ==="; supervisorctl status 2>/dev/null | head -10 || true
echo "=== SYSTEMD POOL ==="; systemctl is-active relay-pool 2>/dev/null || echo "no systemd unit"
echo "=== POOL PROCESS ==="; ps -eo pid,etime,cmd | grep -E 'uvicorn|main:app|relay' | grep -v grep | head -5
echo "=== LISTEN ==="; ss -ltnp 2>/dev/null | grep -E ':(38651|50001|7890|7891|80|443)\b' || true
echo "=== WEB DIST ==="; ls /opt/relay-pool/web_dist 2>/dev/null | head -5; ls /opt/relay-pool/web_dist/app 2>/dev/null | head -20
echo "=== CONFIG (reviewed) ==="; python3 - <<'PY'
import json
try:
    c = json.load(open('/opt/relay-pool/config.json'))
except Exception as e:
    print('config read error', e); raise SystemExit(0)
def rev(k):
    v = c.get(k, '')
    if isinstance(v, str) and v:
        return '%s...(%d chars, sha8=%s)' % (v[:7], len(v), __import__('hashlib').sha256(v.encode()).hexdigest()[:8])
    return repr(v)[:40]
for k in ('auth-key', 'base_url'):
    print(k, '=', rev(k))
print('proxy   =', str(c.get('proxy'))[:60])
print('keys    =', sorted(c.keys())[:30])
PY
echo "=== LOGS DIR ==="; ls -la /opt/relay-pool/data/*.jsonl 2>/dev/null | head; du -sh /opt/relay-pool/data 2>/dev/null
echo "=== HEALTH ==="; curl --noproxy '*' -s -o /dev/null -w 'localhost:38651/v1/models=%{http_code}\n' --max-time 8 http://127.0.0.1:38651/v1/models || true
"""

NGINX = r"""
echo "=== NGINX FILES ==="; ls /etc/nginx/conf.d/ 2>/dev/null
for f in /etc/nginx/conf.d/*.conf; do
  echo "--- $f ---"
  grep -nE '^\s*(location|proxy_pass|auth_basic|proxy_set_header +Host)' "$f" 2>/dev/null | head -60
done
"""


def run(cfg, cmd, timeout=60):
    c = paramiko.SSHClient()
    c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    kw = dict(hostname=cfg["host"], port=cfg["port"], username=cfg["user"], timeout=15,
              allow_agent=False, look_for_keys=False)
    if cfg.get("key"):
        kw["pkey"] = paramiko.RSAKey.from_private_key_file(cfg["key"])
    else:
        kw["password"] = cfg["password"]
    c.connect(**kw)
    _, out, err = c.exec_command(cmd, timeout=timeout)
    o = out.read().decode("utf-8", "replace")
    e = err.read().decode("utf-8", "replace")
    c.close()
    return o, e


if __name__ == "__main__":
    for name, cfg in (("OLD", OLD), ("NEW", NEW)):
        print("\n########## %s %s ##########" % (name, cfg["host"]))
        try:
            o, e = run(cfg, REMOTE)
            print(o.strip())
            if e.strip():
                print("--- stderr ---\n" + e.strip()[:800])
        except Exception as exc:
            print("CONNECT FAILED:", type(exc).__name__, exc)
