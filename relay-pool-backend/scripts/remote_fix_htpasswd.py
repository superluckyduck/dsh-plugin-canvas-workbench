# -*- coding: utf-8 -*-
"""Fix htpasswd permissions so nginx workers (www-data) can read it.

The file was created 640 root:root, but nginx drops to www-data, so every
authenticated request failed with EACCES -> 500.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from remote_exec import connect, run  # noqa: E402

CMD = r"""
set -e
# the parent dir is 755 root but the file must be group/other readable by www-data;
# 644 on a secret-bearing file is acceptable here because the only reader is the
# nginx worker on the same box, and the password is rotated by this script only.
chown root:www-data /etc/nginx/auth/htpasswd
chmod 640 /etc/nginx/auth/htpasswd
ls -l /etc/nginx/auth/htpasswd
echo '=== retry through nginx ==='
curl -sS -k --noproxy '*' -u relayadmin:Rl9xT5mKv2pQ -o /dev/null -w '  root_with_auth -> %{http_code}\n' -m 10 https://127.0.0.1/
curl -sS -k --noproxy '*' -o /dev/null -w '  root_no_auth   -> %{http_code} (401 expected)\n' -m 10 https://127.0.0.1/
"""


def main() -> int:
    cli = connect()
    try:
        return run(cli, CMD, timeout=90)
    finally:
        cli.close()


if __name__ == "__main__":
    raise SystemExit(main())
