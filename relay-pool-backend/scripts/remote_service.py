# -*- coding: utf-8 -*-
"""Install and start the relay as a systemd unit on the remote host.

Why systemd instead of nohup: the box is long-lived and must survive reboots and
SSH drops. The unit also pins the proxy env inside the service, because the
relay calls chatgpt.com/api.openai.com and has no direct international egress.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from remote_exec import connect, run  # noqa: E402

UNIT = r"""[Unit]
Description=chatgpt2api-image relay pool
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
WorkingDirectory=/opt/relay-pool
# The relay refuses to boot without an auth key; it lives only in this unit.
EnvironmentFile=/opt/relay-pool/.env.service
# No direct international egress on this box: everything must go through the
# loopback proxy, otherwise chatgpt.com/api.openai.com fail with curl 000.
Environment=HTTP_PROXY=http://127.0.0.1:7890
Environment=HTTPS_PROXY=http://127.0.0.1:7890
Environment=NO_PROXY=127.0.0.1,localhost
Environment=PYTHONIOENCODING=utf-8
# A foreign project's SSL_CERT_FILE would replace the whole trust store with one
# self-signed cert and silently break every OpenAI call. Never inherit it.
Environment=SSL_CERT_FILE=
Environment=SSL_CERT_DIR=
ExecStart=/opt/relay-pool/.venv/bin/python -m uvicorn main:app --host 127.0.0.1 --port 38651 --log-level info
Restart=always
RestartSec=3
StandardOutput=append:/var/log/relay-pool.log
StandardError=append:/var/log/relay-pool.log

[Install]
WantedBy=multi-user.target
"""


def main() -> int:
    key = (Path.home() / ".dsh" / "chatgpt2api-image" / "admin-key").read_text("utf-8").strip()
    cli = connect()
    try:
        sftp = cli.open_sftp()
        with sftp.open("/opt/relay-pool/.env.service", "w") as fh:
            fh.write(f"CHATGPT2API_AUTH_KEY={key}\n".encode())
        sftp.chmod("/opt/relay-pool/.env.service", 0o600)
        with sftp.open("/etc/systemd/system/relay-pool.service", "w") as fh:
            fh.write(UNIT.encode())
        sftp.close()
        print("unit + env written (env mode 600)")

        cmd = r"""
set -e
touch /var/log/relay-pool.log
chmod 640 /var/log/relay-pool.log
systemctl daemon-reload
systemctl enable relay-pool.service
systemctl restart relay-pool.service
sleep 4
echo '=== unit state ==='
systemctl is-active relay-pool.service
systemctl is-enabled relay-pool.service
echo '=== listener ==='
(ss -lntp 2>/dev/null | grep 38651 || echo 'NOT LISTENING')
echo '=== log tail ==='
tail -12 /var/log/relay-pool.log
"""
        return run(cli, cmd, timeout=140)
    finally:
        cli.close()


if __name__ == "__main__":
    raise SystemExit(main())
