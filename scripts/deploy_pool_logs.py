"""Deploy the log-management changes to both remote pool servers.

Steps per host:
  1. copy the local backend files that carry the log changes
  2. restart the pool service
  3. upload the newly built web_dist
  4. verify /api/logs/summary + /logs/ asset availability

Use --dry-run to only print the plan. Secrets are never printed.
"""
import os
import posixpath
import sys
import time

import paramiko

SRC = r"C:\Users\Administrator\.dsh\chatgpt2api-image\source"

OLD = dict(name="OLD", host="eizq1497375.bohrium.tech", port=22, root="/opt/relay-pool",
           restart="supervisorctl restart relay-pool", user=None)
NEW = dict(name="NEW", host="159.75.42.33", port=22, root="/home/ubuntu/relay-pool",
           restart="sudo systemctl restart relay-pool", user="ubuntu", key=r"E:\apps\no\111.pem")

lines = [l.strip() for l in open(r"E:\apps\project\远程服务器永久22.txt", encoding="utf-8") if l.strip()]
import re
OLD["user"] = re.search(r"ssh\s+(\S+)@", lines[0]).group(1)
OLD["password"] = lines[1]

BACKEND = ["api/system.py", "api/support.py", "api/app.py", "services/log_service.py"]


def connect(cfg):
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
    o = out.read().decode("utf-8", "replace")
    e = err.read().decode("utf-8", "replace")
    rc = out.channel.recv_exit_status()
    return rc, o, e


def deploy_backend(c, cfg, dry):
    sftp = c.open_sftp()
    for rel in BACKEND:
        local = os.path.join(SRC, rel)
        remote = posixpath.join(cfg["root"], rel)
        size = os.path.getsize(local)
        print("  upload %-28s %7d B -> %s" % (rel, size, remote))
        if dry:
            continue
        st = sftp.stat(remote)
        sftp.put(local, remote)  # paramiko keeps the existing mode on overwrite
        print("    remote %d -> %d B" % (st.st_size, sftp.stat(remote).st_size))
    sftp.close()


def deploy_web(c, cfg, dry):
    # Production is served under nginx's /relay/ prefix, so upload the raw build
    # output (which keeps /relay/_next/...) rather than the local web_dist whose
    # prefix was stripped for the direct 127.0.0.1:38651 instance.
    out_dir = os.path.join(SRC, "web", "out")
    files = []
    for base, _dirs, names in os.walk(out_dir):
        for n in names:
            full = os.path.join(base, n)
            files.append((full, os.path.relpath(full, out_dir).replace("\\", "/")))
    print("  web_dist files: %d" % len(files))
    if dry:
        return
    sftp = c.open_sftp()
    target_root = posixpath.join(cfg["root"], "web_dist.new")
    rsh(c, "rm -rf %s" % target_root)
    rsh(c, "mkdir -p %s" % target_root)
    dirs = set()
    total = 0
    for full, rel in files:
        remote = posixpath.join(target_root, rel)
        d = posixpath.dirname(remote)
        if d not in dirs:
            rsh(c, "mkdir -p %s" % d)
            dirs.add(d)
        sftp.put(full, remote)
        total += os.path.getsize(full)
    print("  uploaded %.1f KB" % (total / 1024.0))
    rc, o, e = rsh(c, "cd %s && rm -rf web_dist.bak-$(date +%%Y%%m%%d-%%H%%M%%S) && "
                      "mv web_dist web_dist.bak-$(date +%%Y%%m%%d-%%H%%M%%S) && mv web_dist.new web_dist && "
                      "ls web_dist | wc -l" % cfg["root"])
    print("  swap rc=%d out=%s err=%s" % (rc, o.strip(), e.strip()[:200]))
    sftp.close()


def verify(c, cfg, key):
    base = "curl --noproxy '*' -s -o /dev/null -w '%{http_code}' --max-time 10 -H 'Authorization: Bearer " + key + "' "
    cmds = [
        ("summary", base + "http://127.0.0.1:38651/api/logs/summary"),
        ("logs-call", base + "'http://127.0.0.1:38651/api/logs?type=call&limit=3'"),
        ("summary-range", base + 'http://127.0.0.1:38651/api/logs/summary?start_date=2026-12-02&end_date=2026-12-02'),
        ("summary-noRange", "curl --noproxy '*' -s --max-time 10 -H 'Authorization: Bearer " + key + "' http://127.0.0.1:38651/api/logs/summary | head -c 120 ; echo"),
        ("logs-page", "curl --noproxy '*' -s -o /dev/null -w '%{http_code}' --max-time 10 http://127.0.0.1:38651/logs/"),
        ("log-chunk", "curl --noproxy '*' -s --max-time 10 http://127.0.0.1:38651/logs/ | grep -o '/_next/static/chunks/app/logs/[^\"]*' | head -1"),
        ("relay-prefix-left", "grep -c '/relay/' " + cfg["root"] + "/web_dist/logs/index.html 2>/dev/null || echo 0"),
    ]
    for label, cmd in cmds:
        rc, o, e = rsh(c, cmd)
        print("  %-18s rc=%d %s %s" % (label, rc, o.strip()[:160], e.strip()[:120]))


def read_key(cfg):
    """Read the pool's auth-key without printing it."""
    c = connect(cfg)
    rc, o, e = rsh(c, "python3 -c \"import json;print(json.load(open('%s/config.json'))['auth-key'])\"" % cfg["root"])
    c.close()
    return o.strip()


if __name__ == "__main__":
    dry = "--dry-run" in sys.argv
    verify_only = "--verify-only" in sys.argv
    only = [a for a in sys.argv[1:] if a in ("OLD", "NEW")]
    for cfg in (OLD, NEW):
        if only and cfg["name"] not in only:
            continue
        print("\n########## %s %s ##########" % (cfg["name"], cfg["host"]))
        c = connect(cfg)
        key = read_key(cfg)
        print("  auth-key len=%d" % len(key))
        if verify_only:
            verify(c, cfg, key)
            c.close()
            continue
        deploy_backend(c, cfg, dry)
        if not dry:
            rc, o, e = rsh(c, cfg["restart"], timeout=90)
            print("  restart rc=%d %s %s" % (rc, o.strip()[:200], e.strip()[:200]))
            time.sleep(6)
        deploy_web(c, cfg, dry)
        if not dry:
            time.sleep(1)
            verify(c, cfg, key)
        c.close()
