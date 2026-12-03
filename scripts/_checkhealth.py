import paramiko, re

NEW = dict(host="159.75.42.33", port=22, user="ubuntu", key=r"E:\apps\no\111.pem")
lines = [l.strip() for l in open(r"E:\apps\project\远程服务器永久22.txt", encoding="utf-8") if l.strip()]
OLD = dict(host="eizq1497375.bohrium.tech", port=22,
           user=re.search(r"ssh\s+(\S+)@", lines[0]).group(1), password=lines[1])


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


def rsh(c, cmd, timeout=90):
    _, out, err = c.exec_command(cmd, timeout=timeout)
    return out.channel.recv_exit_status(), out.read().decode("utf-8", "replace"), err.read().decode("utf-8", "replace")


cmds = [
    ("procs", "ps -eo pid,ppid,etime,args | grep -E 'uvicorn|main:app' | grep -v grep"),
    ("health", "curl --noproxy '*' -s -o /dev/null -w '%{http_code}' --max-time 5 http://127.0.0.1:38651/logs/"),
    ("summary-key", "curl --noproxy '*' -s --max-time 15 -H \"Authorization: Bearer $(python3 -c \\\"import json;print(json.load(open('ROOT/config.json'))['auth-key'])\\\")\" http://127.0.0.1:38651/api/logs/summary | head -c 100"),
]
for name, cfg, root in (("NEW", NEW, "/home/ubuntu/relay-pool"), ("OLD", OLD, "/opt/relay-pool")):
    c = conn(cfg)
    print("####", name)
    for label, cmd in cmds:
        rc, o, e = rsh(c, cmd.replace("ROOT", root))
        print("  %-12s rc=%d %s %s" % (label, rc, o.strip()[:400], e.strip()[:150]))
    c.close()
