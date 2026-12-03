#!/usr/bin/env python
"""Run a remote command over SSH using credentials from 远程服务器永久22.txt.
Usage: python scripts/ssh_run.py "<shell command>" [timeout_seconds]
"""
import sys, paramiko, re

CRED = r"E:\apps\project\远程服务器永久22.txt"
lines = [l.strip() for l in open(CRED, encoding="utf-8") if l.strip()]
host = re.search(r"@([^\s]+)", lines[0]).group(1)
user = re.search(r"ssh\s+(\S+)@", lines[0]).group(1)
password = lines[1]

if sys.argv[1] == "--file":
    cmd = open(sys.argv[2], encoding="utf-8").read()
    timeout = int(sys.argv[3]) if len(sys.argv) > 3 else 30
else:
    cmd = sys.argv[1] if len(sys.argv) > 1 else "echo ok"
    timeout = int(sys.argv[2]) if len(sys.argv) > 2 else 30

client = paramiko.SSHClient()
client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
client.connect(host, port=22, username=user, password=password, timeout=20,
               look_for_keys=False, allow_agent=False)
stdin, stdout, stderr = client.exec_command(cmd, timeout=timeout)
out = stdout.read().decode("utf-8", "replace")
err = stderr.read().decode("utf-8", "replace")
rc = stdout.channel.recv_exit_status()
client.close()
print("=== STDOUT ===")
print(out)
if err.strip():
    print("=== STDERR ===")
    print(err)
print(f"=== EXIT {rc} ===")
