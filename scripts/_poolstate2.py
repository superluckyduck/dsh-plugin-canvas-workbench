"""Read-only detail probe: new server pool layout + nginx routing for both hosts.

No configuration is modified. Secrets are reduced to length + sha256 prefix.
"""
import re

import paramiko

OLD = dict(host="eizq1497375.bohrium.tech", port=22)
NEW = dict(host="159.75.42.33", port=22, key=r"E:\apps\no\111.pem", user="ubuntu")

lines = [l.strip() for l in open(r"E:\apps\project\远程服务器永久22.txt", encoding="utf-8") if l.strip()]
OLD["user"] = re.search(r"ssh\s+(\S+)@", lines[0]).group(1)
OLD["password"] = lines[1]

NEW_CMD = r"""
B=/home/ubuntu/relay-pool
echo "=== ROOT ==="; ls -la $B | head -25
echo "=== CONFIG ==="; python3 - <<'PY'
import json, hashlib
for p in ('/home/ubuntu/relay-pool/config.json',):
    try:
        c = json.load(open(p))
    except Exception as e:
        print(p, 'error', e); continue
    k = c.get('auth-key', '')
    print(p, 'auth-key len=%d sha8=%s' % (len(k), hashlib.sha256(k.encode()).hexdigest()[:8]))
    for key in ('base_url', 'proxy'):
        print('  ', key, '=', str(c.get(key))[:70])
    print('   keys=', len(c))
PY
echo "=== DATA ==="; du -sh $B/data 2>/dev/null; ls -la $B/data/*.jsonl 2>/dev/null
echo "=== WEB_DIST ==="; ls $B/web_dist 2>/dev/null | head -5; echo "count=$(ls $B/web_dist 2>/dev/null | wc -l)"
echo "=== UNIT ==="; systemctl cat relay-pool 2>/dev/null | head -25
echo "=== MIHOMO ==="; systemctl is-active mihomo 2>/dev/null; ss -ltnp | grep 7890
echo "=== NGINX/DOCKER ==="; systemctl list-units --type=service --state=running 2>/dev/null | grep -Ei 'nginx|docker' | head
docker ps --format '{{.Names}} {{.Image}} {{.Ports}}' 2>/dev/null | head
echo "=== PUBLIC ENTRY ==="; for u in http://127.0.0.1/ http://127.0.0.1:38651/ http://127.0.0.1/v1/models; do printf '%s -> ' "$u"; curl --noproxy '*' -s -o /dev/null -w '%{http_code} %{content_type}\n' --max-time 6 -H 'Authorization: Bearer x' "$u"; done
"""

NGINX_CONTAINER = r"""
echo "=== container nginx conf files ==="
docker exec $(docker ps -q --filter name=nginx | head -1) sh -c 'ls /etc/nginx/conf.d/ 2>/dev/null; grep -rn "server_name\|listen\|location\|proxy_pass" /etc/nginx/conf.d/*.conf 2>/dev/null | head -60' 2>&1 | head -70
"""

OLD_NGINX = r"""
echo "=== edgeever.conf locations ==="
grep -nE '^\s*(server_name|listen|location|proxy_pass)' /etc/nginx/conf.d/edgeever.conf 2>/dev/null | head -50
"""

NGX = dict(OLD=OLD_NGINX, NEW=NGINX_CONTAINER)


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
    o, e = run(NEW, NEW_CMD)
    print("########## NEW layout ##########")
    print(o.strip())
    if e.strip():
        print("--- stderr ---\n" + e.strip()[:500])
    for name, cfg in (("OLD nginx", OLD), ("NEW nginx", NEW)):
        o, e = run(cfg, NGX[name.split()[0]])
        print("\n########## %s ##########" % name)
        print(o.strip()[:3000])
        if e.strip():
            print("--- stderr ---\n" + e.strip()[:400])
