import json, paramiko, re, sys

NEW = dict(host="159.75.42.33", port=22, user="ubuntu", key=r"E:\apps\no\111.pem")
OLD = dict(host="eizq1497375.bohrium.tech", port=22)
lines = [l.strip() for l in open(r"E:\apps\project\远程服务器永久22.txt", encoding="utf-8") if l.strip()]
OLD["user"] = re.search(r"ssh\s+(\S+)@", lines[0]).group(1)
OLD["password"] = lines[1]

ROOT = {"OLD": "/opt/relay-pool", "NEW": "/home/ubuntu/relay-pool"}


def conn(cfg):
    c = paramiko.SSHClient()
    c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    kw = dict(hostname=cfg["host"], port=cfg["port"], username=cfg["user"], timeout=15,
              allow_agent=False, look_for_keys=False)
    if cfg.get("key"):
        kw["pkey"] = paramiko.RSAKey.from_private_key_file(cfg["key"])
    else:
        kw["password"] = cfg["password"]
    c.connect(**kw)
    return c


def rsh(c, cmd, timeout=60):
    _, out, err = c.exec_command(cmd, timeout=timeout)
    o = out.read().decode("utf-8", "replace")
    e = err.read().decode("utf-8", "replace")
    return out.channel.recv_exit_status(), o, e


for name, cfg in (("NEW", NEW), ("OLD", OLD)):
    c = conn(cfg)
    root = ROOT[name]
    rc, o, e = rsh(c, "grep -n 'all' %s/services/log_service.py | head -5" % root)
    print("==", name, "log_service _matches_filters:", o.strip()[:200], e.strip()[:100])
    rc, o, e = rsh(c, "grep -n 'counts' %s/api/system.py %s/services/log_service.py | head -5" % (root, root))
    print("==", name, "counts:", o.strip()[:300], e.strip()[:100])
    if name == "NEW":
        port = 38651
    else:
        port = 38651
    rc, o, e = rsh(c, "curl --noproxy '*' -s --max-time 10 'http://127.0.0.1:%d/api/logs?type=all&limit=2'" % port)
    print("== all-type:", o.strip()[:120], e.strip()[:100])
    c.close()
