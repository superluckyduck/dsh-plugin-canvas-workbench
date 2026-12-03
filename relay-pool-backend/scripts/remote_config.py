# -*- coding: utf-8 -*-
"""Write the remote config.json: auth-key + outbound proxy, then report it.

Why a script: the auth-key is a secret. Passing it through a shell argv would
leak it into `ps` on the host and into this transcript. It is read from the
local admin-key file and written over SFTP directly.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from remote_exec import connect  # noqa: E402

POOL = Path.home() / ".dsh" / "chatgpt2api-image"
ADMIN_KEY = (POOL / "admin-key").read_text("utf-8").strip()
REMOTE_CONFIG = "/opt/relay-pool/config.json"
PROXY = "http://127.0.0.1:7890"


def main() -> int:
    cli = connect()
    try:
        sftp = cli.open_sftp()
        with sftp.open(REMOTE_CONFIG, "r") as fh:
            cfg = json.loads(fh.read().decode("utf-8"))
        cfg["auth-key"] = ADMIN_KEY
        # Route every outbound call through the host's loopback proxy; without it
        # chatgpt.com/api.openai.com time out (curl 000) because the box has no
        # direct international egress.
        cfg["proxy"] = PROXY
        blob = json.dumps(cfg, ensure_ascii=False, indent=2).encode("utf-8")
        with sftp.open(REMOTE_CONFIG, "w") as fh:
            fh.write(blob)
        sftp.close()
        print(f"wrote {REMOTE_CONFIG} ({len(blob)} bytes)")
        print("auth-key set:", bool(cfg.get("auth-key")), "len:", len(cfg.get("auth-key") or ""))
        print("proxy      :", cfg.get("proxy"))
        # never print the key itself
    finally:
        cli.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
