# -*- coding: utf-8 -*-
"""Finish the nginx front-end without relying on apache2-utils.

apache2-utils is unavailable on this image, so the htpasswd entry is generated
with Python's crypt module (SHA-512, $6$), which nginx accepts natively.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from remote_exec import connect, run  # noqa: E402

SETUP = r"""
set -e
mkdir -p /etc/nginx/ssl /etc/nginx/auth

if [ ! -f /etc/nginx/ssl/relay.crt ]; then
  openssl req -x509 -nodes -newkey rsa:2048 -days 3650 \
    -keyout /etc/nginx/ssl/relay.key -out /etc/nginx/ssl/relay.crt \
    -subj "/CN=eizq1497375.bohrium.tech" >/dev/null 2>&1
  echo 'cert generated'
fi
chmod 600 /etc/nginx/ssl/relay.key

# python3.13 dropped the crypt module, so hash with openssl -6 (SHA-512), which
# is exactly the format nginx reads from htpasswd.
HASH=$(openssl passwd -6 'Rl9xT5mKv2pQ')
printf 'relayadmin:%s\n' "$HASH" > /etc/nginx/auth/htpasswd
echo "htpasswd written ($(cut -d: -f2 /etc/nginx/auth/htpasswd | cut -c1-4)...)"
chmod 640 /etc/nginx/auth/htpasswd

cat > /etc/nginx/sites-available/relay-pool <<'NGX'
server {
    listen 80;
    server_name _;
    return 301 https://$host$request_uri;
}

server {
    listen 443 ssl;
    server_name _;

    ssl_certificate     /etc/nginx/ssl/relay.crt;
    ssl_certificate_key /etc/nginx/ssl/relay.key;
    ssl_protocols       TLSv1.2 TLSv1.3;

    auth_basic           "relay";
    auth_basic_user_file /etc/nginx/auth/htpasswd;

    client_max_body_size 64m;
    proxy_read_timeout   600s;
    proxy_send_timeout   600s;

    location / {
        proxy_pass         http://127.0.0.1:38651;
        proxy_http_version 1.1;
        proxy_set_header   Host              $host;
        proxy_set_header   X-Real-IP         $remote_addr;
        proxy_set_header   X-Forwarded-For   $proxy_add_x_forwarded_for;
        proxy_set_header   X-Forwarded-Proto $scheme;
        proxy_buffering    off;
    }
}
NGX

mkdir -p /etc/nginx/sites-enabled
rm -f /etc/nginx/sites-enabled/default
ln -sf /etc/nginx/sites-available/relay-pool /etc/nginx/sites-enabled/relay-pool

nginx -t 2>&1
if pgrep -x nginx >/dev/null; then
  nginx -s reload && echo 'nginx reloaded'
else
  nginx && echo 'nginx started'
fi
sleep 1
echo '=== local checks ==='
curl -sS -k -o /dev/null -w 'https_noauth:%{http_code}\n' -m 8 https://127.0.0.1/ || true
curl -sS -k -u relayadmin:Rl9xT5mKv2pQ -o /dev/null -w 'https_auth:%{http_code}\n' -m 8 https://127.0.0.1/ || true
curl -sS -o /dev/null -w 'http_redirect:%{http_code}\n' -m 8 http://127.0.0.1/ || true
"""


def main() -> int:
    cli = connect()
    try:
        return run(cli, SETUP, timeout=240)
    finally:
        cli.close()


if __name__ == "__main__":
    raise SystemExit(main())
