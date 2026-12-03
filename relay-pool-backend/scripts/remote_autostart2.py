# -*- coding: utf-8 -*-
"""Start the keeper in isolation, verify the relay comes back, then install cron.

Split from the previous attempt because a single combined command hung the SSH
channel (exit -1). Each step is verified before the next.
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from remote_exec import connect, run  # noqa: E402

START_KEEPER = r"""
cd /opt/relay-pool
pkill -f 'relay-keeper.sh' 2>/dev/null || true
sleep 1
setsid bash -c 'exec /opt/relay-pool/relay-keeper.sh' >/dev/null 2>&1 </dev/null &
disown 2>/dev/null || true
echo 'keeper launched'
"""

VERIFY = r"""
echo "keeper pids: $(pgrep -f 'relay-keeper.sh' | tr '\n' ' ')"
echo "relay pid:   $(cat /opt/relay-pool/pool.pid 2>/dev/null || echo none)"
/opt/relay-pool/.venv/bin/python -c "import socket;s=socket.socket();s.settimeout(1);print('  38651:', 'OPEN' if s.connect_ex(('127.0.0.1',38651))==0 else 'closed');s.close()"
tail -3 /var/log/relay-keeper.log 2>/dev/null
"""

CRON = r"""
echo '=== cron daemon running? ==='
(pgrep -x cron >/dev/null && echo 'cron active') || (pgrep -x crond >/dev/null && echo 'crond active') || echo 'NO cron daemon'
echo '=== install @reboot (non-interactive) ==='
timeout 20 bash -c "( crontab -l 2>/dev/null | grep -v 'relay-keeper'; echo '@reboot /opt/relay-pool/relay-keeper.sh' ) | crontab -" && echo 'crontab installed' || echo 'crontab failed'
timeout 10 crontab -l 2>/dev/null | grep relay || echo 'not listed'
"""


def main() -> int:
    cli = connect()
    try:
        run(cli, START_KEEPER, timeout=30)
        # short, bounded poll for growth: the relay pidfile should appear
        for i in range(8):
            time.sleep(2)
            stdin, stdout, _ = cli.exec_command(
                "test -f /opt/relay-pool/pool.pid && cat /opt/relay-pool/pool.pid || echo none", timeout=15
            )
            pid = stdout.read().decode().strip()
            print(f"  poll {i + 1}: relay pid = {pid}")
            if pid != "none":
                break
        run(cli, VERIFY, timeout=30)
        run(cli, CRON, timeout=60)
        return 0
    finally:
        cli.close()


if __name__ == "__main__":
    raise SystemExit(main())
