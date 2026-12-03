# -*- coding: utf-8 -*-
"""Inspect supervisord, the real init system here, and register the relay with it.

PID 1 is `sh -c /usr/bin/supervisord` — so supervisord is the supported way to
run a persistent service on this box, far better than the keeper loop. Register
the relay as a supervised program so it starts on boot and is restarted on exit.
Keep the keeper running until supervisord owns the process, then retire the
keeper to avoid two supervisors fighting over the same port.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from remote_exec import connect, run  # noqa: E402

CONF = r"""[program:relay-pool]
; 本地号池反代（chatgpt2api-image）。出口走 127.0.0.1:7890 代理（英国）。
directory=/opt/relay-pool
environment=HTTP_PROXY="http://127.0.0.1:7890",HTTPS_PROXY="http://127.0.0.1:7890",NO_PROXY="127.0.0.1,localhost",PYTHONIOENCODING="utf-8"
command=/opt/relay-pool/.venv/bin/python -m uvicorn main:app --host 127.0.0.1 --port 38651 --log-level info
autostart=true
autorestart=true
startsecs=5
startretries=10
stopsignal=TERM
stopwaitsecs=10
redirect_stderr=true
stdout_logfile=/var/log/relay-pool.log
stdout_logfile_maxbytes=20MB
stdout_logfile_backups=3
"""


def main() -> int:
    cli = connect()
    try:
        sftp = cli.open_sftp()
        with sftp.open("/etc/supervisor/conf.d/relay-pool.conf", "w") as fh:
            fh.write(CONF.encode())
        sftp.close()
        return run(cli, r"""
echo '=== existing supervisor programs ==='
ls -1 /etc/supervisor/conf.d/ 2>/dev/null
echo '=== supervisorctl status (before) ==='
supervisorctl status 2>&1 | head -10 || echo 'supervisorctl unavailable'
echo '=== note: env file injects the auth key; supervisor cannot read .env.service ==='
echo '=== reread and update ==='
supervisorctl reread 2>&1
supervisorctl update 2>&1
sleep 6
echo '=== status (after) ==='
supervisorctl status 2>&1 | head -10
""", timeout=120)
    finally:
        cli.close()


if __name__ == "__main__":
    raise SystemExit(main())
