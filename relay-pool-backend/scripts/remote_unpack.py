# -*- coding: utf-8 -*-
"""Unpack the payload on the remote host and report the dependency surface."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from remote_exec import connect, run  # noqa: E402

CMD = r"""
set -e
cd /opt/relay-pool
tar -xzf relay.tar.gz
rm -f relay.tar.gz
echo '=== unpacked ==='
ls -1 | head -20
echo '=== pyproject deps ==='
sed -n '/dependencies/,/]/p' pyproject.toml
echo '=== python version pin ==='
cat .python-version 2>/dev/null || echo 'none'
echo '=== has uv? ==='
(command -v uv >/dev/null && uv --version) || echo 'no uv'
echo '=== web_dist check ==='
test -f web_dist/index.html && echo "web_dist OK ($(find web_dist -type f | wc -l) files)" || echo 'web_dist MISSING'
"""


def main() -> int:
    cli = connect()
    try:
        return run(cli, CMD, timeout=120)
    finally:
        cli.close()


if __name__ == "__main__":
    raise SystemExit(main())
