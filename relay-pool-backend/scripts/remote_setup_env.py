# -*- coding: utf-8 -*-
"""Install uv on the remote host and build the relay venv with Python 3.13.

Why uv: pyproject pins .python-version=3.13 but the host ships 3.12.4, and
curl-cffi (the HTTP engine the relay uses to reach OpenAI) is version
sensitive. uv fetches a managed 3.13 and resolves uv.lock reproducibly.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from remote_exec import connect, run  # noqa: E402

# pip mirrors first (host cannot reach files.pythonhosted.org reliably without proxy);
# uv itself must go through the proxy since astral.sh is not reachable directly.
CMD = r"""
set -e
export HTTPS_PROXY=http://127.0.0.1:7890
export HTTP_PROXY=http://127.0.0.1:7890
echo '=== installing uv ==='
if ! command -v uv >/dev/null 2>&1; then
  curl -LsSf -x http://127.0.0.1:7890 https://astral.sh/uv/install.sh | sh
  export PATH="$HOME/.local/bin:$PATH"
fi
command -v uv || ls -l $HOME/.local/bin/uv
$HOME/.local/bin/uv --version || uv --version
"""

SYNC = r"""
set -e
export PATH="$HOME/.local/bin:$PATH"
export HTTPS_PROXY=http://127.0.0.1:7890
export HTTP_PROXY=http://127.0.0.1:7890
cd /opt/relay-pool
echo '=== python 3.13 install ==='
uv python install 3.13
echo '=== venv + sync ==='
uv venv --python 3.13 .venv
uv pip install --python .venv/bin/python -r pyproject.toml 2>&1 | tail -15
echo '=== verify ==='
.venv/bin/python -V
.venv/bin/python -c "import fastapi,uvicorn,curl_cffi,PIL,sqlalchemy;print('deps ok')"
"""


def main() -> int:
    step = sys.argv[1] if len(sys.argv) > 1 else "uv"
    cmd = CMD if step == "uv" else SYNC
    cli = connect()
    try:
        return run(cli, cmd, timeout=420)
    finally:
        cli.close()


if __name__ == "__main__":
    raise SystemExit(main())
