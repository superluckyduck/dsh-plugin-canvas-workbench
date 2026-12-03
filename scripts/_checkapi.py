import json, paramiko, re

NEW = dict(host="159.75.42.33", port=22, user="ubuntu", key=r"E:\apps\no\111.pem")
lines = [l.strip() for l in open(r"E:\apps\project\远程服务器永久22.txt", encoding="utf-8") if l.strip()]
OLD = dict(host="eizq1497375.bohrium.tech", port=22,
           user=re.search(r"ssh\s+(\S+)@", lines[0]).group(1), password=lines[1])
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
    return out.channel.recv_exit_status(), out.read().decode("utf-8", "replace"), err.read().decode("utf-8", "replace")


for name, cfg in (("NEW", NEW), ("OLD", OLD)):
    c = conn(cfg)
    root = ROOT[name]
    rc, key, _ = rsh(c, "python3 -c \"import json;print(json.load(open('%s/config.json'))['auth-key'])\"" % root)
    key = key.strip()
    for label, url in (
        ("all", "http://127.0.0.1:38651/api/logs?type=all&limit=2"),
        ("call", "http://127.0.0.1:38651/api/logs?type=call&limit=2"),
        ("summary-today", "http://127.0.0.1:38651/api/logs/summary?start_date=2026-12-02&end_date=2026-12-02"),
    ):
        rc, o, e = rsh(c, "curl --noproxy '*' -s --max-time 15 -H 'Authorization: Bearer %s' '%s'" % (key, url))
        short = o.strip()
        if label == "summary-today":
            try:
                d = json.loads(short)
                tot = d.get("totals", {})
                short = "totals=%s days=%d" % (json.dumps({k: tot.get(k) for k in ("items", "days", "call_total", "call_success", "account_total")}), len(d.get("days", [])))
            except Exception as exc:
                short = "ERR %s :: %s" % (exc, short[:120])
        else:
            short = short[:150]
        print("[%s] %-14s %s" % (name, label, short))
    c.close()
