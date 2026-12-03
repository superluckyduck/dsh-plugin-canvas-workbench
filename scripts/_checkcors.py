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


def rsh(c, cmd, timeout=120):
    _, out, err = c.exec_command(cmd, timeout=timeout)
    return out.channel.recv_exit_status(), out.read().decode("utf-8", "replace"), err.read().decode("utf-8", "replace")


def probe(c, root, port):
    rc, key, _ = rsh(c, "python3 -c \"import json;print(json.load(open('%s/config.json'))['auth-key'])\"" % root)
    key = key.strip()
    # 目标：模拟浏览器跨域请求：Origin 头 + 真实 UA，看是不是网关/CORS 层拦掉了
    for label, extra in (
        ("plain", ""),
        ("origin", "-H 'Origin: https://moreimage.lucky996.online' -H 'Referer: https://moreimage.lucky996.online/relay/logs/'"),
        ("ua", "-A 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/140 Safari/537.36'"),
        ("preflight", "-X OPTIONS -H 'Origin: https://moreimage.lucky996.online' -H 'Access-Control-Request-Method: GET' -H 'Access-Control-Request-Headers: authorization'"),
    ):
        cmd = ("curl --noproxy '*' -s -D - -o /dev/null --max-time 15 %s -H 'Authorization: Bearer %s' "
               "'http://127.0.0.1:%d/api/logs/summary?start_date=2026-12-02&end_date=2026-12-02'" % (extra, key, port))
        rc, o, e = rsh(c, cmd)
        first = o.strip().splitlines()[0] if o.strip() else "-"
        cors = [l.strip() for l in o.splitlines() if l.lower().startswith("access-control")]
        print("  %-10s %s | %s" % (label, first, " ; ".join(cors)))
    rc, o, e = rsh(c, "tail -n 30 %s/*.log 2>/dev/null | tail -n 12" % root)
    print("  log tail:", o.strip()[-600:])


for name, cfg, root, port in (("NEW", NEW, "/home/ubuntu/relay-pool", 38651), ("OLD", OLD, "/opt/relay-pool", 38651)):
    c = conn(cfg)
    print("####", name)
    probe(c, root, port)
    c.close()
