# -*- coding: utf-8 -*-
"""Final auth layout: Bearer-only for the machine API, Basic for the human UI.

The Next.js UI calls /api/* with Authorization: Bearer <relay key>. If nginx
also demands Basic on those paths the browser cannot satisfy both headers on one
request, so the UI breaks (observed: /api/settings -> nginx 401 page).

Rule:
    /relay/v1/    -> Bearer only (OpenAI compatible, no Basic)
    /relay/api/   -> Bearer only (号池自己的 key 鉴权)
    /relay/*      -> Basic auth (静态页面；含账号导入表单的页面无法在别处收口)

The UI pages therefore require a password to even load, which is the real place
an attacker would need to stand. The API remains key-gated by the relay itself.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from remote_exec import connect, run  # noqa: E402

PROXY_HEADERS = r"""        proxy_http_version 1.1;
        proxy_set_header   Host              $host;
        proxy_set_header   X-Real-IP         $remote_addr;
        proxy_set_header   X-Forwarded-For   $proxy_add_x_forwarded_for;
        proxy_set_header   X-Forwarded-Proto $scheme;
        proxy_set_header   X-Forwarded-Prefix /relay;
        proxy_buffering    off;
        proxy_read_timeout 900s;
        proxy_send_timeout 900s;
        client_max_body_size 200m;
"""

SNIPPET = (
    "# ===== 本地号池反代（relay-pool）=====\n"
    "    # 机器接口：只认号池 Bearer key（Basic 会抢占 Authorization，不能叠加）\n"
    "    location ^~ /relay/v1/ {\n"
    "        proxy_pass         http://127.0.0.1:38651/v1/;\n"
    + PROXY_HEADERS +
    "    }\n"
    "\n"
    "    location ^~ /relay/api/ {\n"
    "        proxy_pass         http://127.0.0.1:38651/api/;\n"
    + PROXY_HEADERS +
    "    }\n"
    "\n"
    "    # 人看的页面：额外一层 Basic 收口\n"
    "    location ^~ /relay/ {\n"
    "        auth_basic           \"relay\";\n"
    "        auth_basic_user_file /etc/nginx/auth/htpasswd;\n"
    "\n"
    "        proxy_pass         http://127.0.0.1:38651/;\n"
    + PROXY_HEADERS +
    "\n"
    "        sub_filter_types text/html text/css application/javascript;\n"
    "        sub_filter_once  off;\n"
    "        sub_filter       'href=\"/_next/' 'href=\"/relay/_next/';\n"
    "        sub_filter       'src=\"/_next/'  'src=\"/relay/_next/';\n"
    "        sub_filter       '\"/_next/static/' '\"/relay/_next/static/';\n"
    "        sub_filter       'href=\"/favicon' 'href=\"/relay/favicon';\n"
    "        sub_filter       'src=\"/favicon'  'src=\"/relay/favicon';\n"
    "    }\n"
)

CHECK = r"""
set -e
CONF=/etc/nginx/conf.d/edgeever.conf
STAMP=$(date +%Y%m%d-%H%M%S)
cp -a "$CONF" "$CONF.bak-relay4-$STAMP"

/opt/relay-pool/.venv/bin/python - <<'PY'
import re
p = "/etc/nginx/conf.d/edgeever.conf"
src = open(p, encoding="utf-8").read()
block = open("/tmp/relay_location.conf", encoding="utf-8").read()
# remove all prior relay blocks (comment + one or more location blocks)
src = re.sub(r"\n[ \t]*#[^\n]*relay-pool[^\n]*\n", "\n", src)
src = re.sub(r"\n[ \t]*location (?:\^~|=) /relay[^{]*\{(?:[^{}]|\{[^{}]*\})*\}[ \t]*\n", "\n", src)
idx = src.rstrip().rfind("}")
open(p, "w", encoding="utf-8").write(src[:idx] + "\n    " + block + src[idx:])
print("final relay blocks installed")
PY
rm -f /tmp/relay_location.conf

if nginx -t 2>&1 | grep -q 'syntax is ok'; then nginx -s reload && echo 'reloaded OK'
else echo 'SYNTAX FAILED, restoring'; cp -a "$CONF.bak-relay4-$STAMP" "$CONF"; exit 1; fi
sleep 1

KEY=$(grep '^CHATGPT2API_AUTH_KEY=' /opt/relay-pool/.env.service | cut -d= -f2-)
echo '=== auth matrix ==='
probe() {
  code=$(curl -sS --noproxy '*' $2 -o /dev/null -w '%{http_code}' -m 15 "http://127.0.0.1:50001$1")
  printf '  %-32s %-8s -> %s\n' "$1" "$3" "$code"
}
probe /relay/ "" "noauth"
probe /relay/ "-u relayadmin:Rl9xT5mKv2pQ" "basic"
probe /relay/accounts/ "" "noauth"
probe /relay/api/accounts "-H 'Authorization: Bearer $KEY'" "bearer"
probe /relay/api/accounts "" "noauth"
probe /relay/v1/models "-H 'Authorization: Bearer $KEY'" "bearer"
probe /relay/api/settings "-H 'Authorization: Bearer $KEY'" "bearer"
echo '=== existing sites ==='
for p in / /zishi/ /huanzhuang/; do curl -sS --noproxy '*' -o /dev/null -w "  $p -> %{http_code}\n" -m 10 "http://127.0.0.1:50001$p"; done
"""


def main() -> int:
    cli = connect()
    try:
        sftp = cli.open_sftp()
        with sftp.open("/tmp/relay_location.conf", "w") as fh:
            fh.write(SNIPPET.encode())
        sftp.close()
        return run(cli, CHECK, timeout=200)
    finally:
        cli.close()


if __name__ == "__main__":
    raise SystemExit(main())
