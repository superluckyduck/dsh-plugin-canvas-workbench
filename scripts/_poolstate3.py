"""Read-only: nginx server blocks on the new server + relay-pool data layout."""
import re

import paramiko

NEW = dict(host="159.75.42.33", port=22, key=r"E:\apps\no\111.pem", user="ubuntu")

CMD = r"""
echo "=== container nginx server blocks ==="
C=$(docker ps -q --filter name=worldnovel-nginx | head -1)
docker exec $C sh -c 'sed -n "1,200p" /etc/nginx/conf.d/default.conf' 2>&1 | grep -nE 'server|listen|server_name|location|proxy_pass|return 30' | head -60
echo "=== moreimage host header from inside ==="
docker exec $C sh -c 'wget -q -S -O /dev/null --header "Host: moreimage.lucky996.online" http://127.0.0.1/ 2>&1 | head -6' 2>&1
echo "=== pool data layout ==="
ls -la /home/ubuntu/relay-pool/data | head -20
ls -la /home/ubuntu/relay-pool/data/*/ 2>/dev/null | head -20
echo "=== logs.jsonl line types ==="
python3 - <<'PY'
import json, collections
c = collections.Counter()
first = {}
for line in open('/home/ubuntu/relay-pool/data/logs.jsonl', encoding='utf-8', errors='replace'):
    line = line.strip()
    if not line:
        continue
    try:
        o = json.loads(line)
    except Exception:
        c['__bad__'] += 1
        continue
    t = o.get('type', '?')
    c[t] += 1
    first.setdefault(t, set(o.get('detail', {}).keys()))
print(dict(c))
for k, v in first.items():
    print(' ', k, '->', sorted(v))
PY
echo "=== pool version / git ==="
cd /home/ubuntu/relay-pool && git log --oneline -3 2>/dev/null || echo "no git"
grep -n 'version' main.py 2>/dev/null | head -3
echo "=== run-relay.sh ==="; cat run-relay.sh
"""


def run(cmd, timeout=60):
    c = paramiko.SSHClient()
    c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    c.connect(NEW["host"], username=NEW["user"], pkey=paramiko.RSAKey.from_private_key_file(NEW["key"]),
              timeout=15, allow_agent=False, look_for_keys=False)
    _, out, err = c.exec_command(cmd, timeout=timeout)
    o = out.read().decode("utf-8", "replace")
    e = err.read().decode("utf-8", "replace")
    c.close()
    return o, e


if __name__ == "__main__":
    o, e = run(CMD)
    print(o.strip()[:6000])
    if e.strip():
        print("--- stderr ---\n" + e.strip()[:500])
