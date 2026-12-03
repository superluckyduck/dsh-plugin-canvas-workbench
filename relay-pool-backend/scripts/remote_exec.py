# -*- coding: utf-8 -*-
"""Non-interactive SSH runner for the remote relay host.

Why: the host only offers password auth and Windows has no sshpass, so every
step would otherwise need a human to type the password. Credentials come from
the file the user pointed at (never echoed back).

Usage:
    python scripts/remote_exec.py --probe
    python scripts/remote_exec.py "uname -a; df -h /"
    python scripts/remote_exec.py --put localfile /remote/dir/
"""
from __future__ import annotations

import sys
from pathlib import Path

import paramiko

CRED_FILE = Path(r"E:\apps\project\远程服务器永久22.txt")
HOST = "eizq1497375.bohrium.tech"
USER = "root"
PORT = 22


def creds() -> tuple[str, str]:
    lines = [ln.strip() for ln in CRED_FILE.read_text("utf-8", errors="replace").splitlines()]
    lines = [ln for ln in lines if ln and not ln.startswith("#")]
    target = lines[0].split()[-1]  # "ssh root@host" -> root@host
    user, _, host = target.rpartition("@")
    return (user or USER), lines[1]


def connect() -> paramiko.SSHClient:
    user, password = creds()
    cli = paramiko.SSHClient()
    cli.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    cli.connect(HOST, port=PORT, username=user, password=password, timeout=20, banner_timeout=30)
    return cli


def run(cli: paramiko.SSHClient, cmd: str, timeout: int = 180) -> int:
    stdin, stdout, stderr = cli.exec_command(cmd, timeout=timeout)
    out = stdout.read().decode("utf-8", errors="replace")
    err = stderr.read().decode("utf-8", errors="replace")
    code = stdout.channel.recv_exit_status()
    if out:
        print(out, end="" if out.endswith("\n") else "\n")
    if err:
        print("[stderr]", err[-3000:], sep="\n")
    print(f"[exit {code}]")
    return code


def probe(cli: paramiko.SSHClient) -> int:
    return run(cli, (
        "echo '=== os ==='; cat /etc/os-release | head -3; "
        "echo '=== arch ==='; uname -m; "
        "echo '=== python ==='; (python3 -V || echo none); "
        "echo '=== disk ==='; df -h / | tail -1; "
        "echo '=== mem ==='; free -m | head -2; "
        "echo '=== cpu ==='; nproc; "
        "echo '=== inbound80 ==='; (ss -lntp | grep -E ':(80|443|38651)\\b' || echo 'none listening'); "
        "echo '=== firewall ==='; (command -v ufw >/dev/null && ufw status || echo 'no ufw'); "
        "echo '=== sysctl ==='; (command -v uname >/dev/null && echo ok)"
    ))


def put(cli: paramiko.SSHClient, local: str, remote: str) -> int:
    sftp = cli.open_sftp()
    print(f"uploading {local} -> {remote}")
    sftp.put(local, remote)
    st = sftp.stat(remote)
    print(f"done, size={st.st_size}")
    sftp.close()
    return 0


def main() -> int:
    args = sys.argv[1:]
    cli = connect()
    try:
        if not args or args[0] == "--probe":
            return probe(cli)
        if args[0] == "--put":
            return put(cli, args[1], args[2])
        return run(cli, " ".join(args))
    finally:
        cli.close()


if __name__ == "__main__":
    raise SystemExit(main())
