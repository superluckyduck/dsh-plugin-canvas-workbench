"""Read-only: log entry schema and account store on the new (production) pool."""
import paramiko

NEW = dict(host="159.75.42.33", key=r"E:\apps\no\111.pem", user="ubuntu")

CMD = r"""
python3 - <<'PY'
import json, collections
path = '/home/ubuntu/relay-pool/data/logs.jsonl'
c = collections.Counter(); keys = {}; times = []
for line in open(path, encoding='utf-8', errors='replace'):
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
    keys.setdefault(t, sorted((o.get('detail') or {}).keys()))
    times.append(str(o.get('time', '')))
print('COUNTS', dict(c))
for k, v in keys.items():
    print(' ', k, '->', v)
print('TIME RANGE', min(times) if times else '-', '->', max(times) if times else '-')
last = None
for line in open(path, encoding='utf-8', errors='replace'):
    if line.strip():
        last = line
print('LAST', json.dumps(json.loads(last), ensure_ascii=False)[:500])
PY
echo '--- auth_keys ---'
python3 -c "import json;d=json.load(open('/home/ubuntu/relay-pool/data/auth_keys.json'));print(d if len(str(d))<400 else str(d)[:400])"
echo '--- accounts ---'
python3 - <<'PY'
import json, collections
d = json.load(open('/home/ubuntu/relay-pool/data/accounts.json'))
a = d.get('accounts') if isinstance(d, dict) else d
print('count', len(a))
print('status', collections.Counter(x.get('status') for x in a))
print('sample keys', sorted(a[0].keys())[:20])
PY
echo '--- main.py version ---'
grep -n -i 'version' /home/ubuntu/relay-pool/main.py | head -5
echo '--- config log fields ---'
python3 -c "import json;c=json.load(open('/home/ubuntu/relay-pool/config.json'));print('log_levels=',c.get('log_levels'));print('retention=',c.get('image_retention_days'))"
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
    print(o.strip()[:4000])
    if e.strip():
        print("--- stderr ---\n" + e.strip()[:600])
