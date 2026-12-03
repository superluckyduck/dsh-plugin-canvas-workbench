# -*- coding: utf-8 -*-
"""Export the local account (access_token + refresh_token) to the remote relay.

Why: the user already imported an account locally; redoing the OAuth dance on the
server is unnecessary. We copy the secret store over SFTP and let the relay read
it. Tokens are never printed.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from remote_exec import connect  # noqa: E402

LOCAL_ACCOUNTS = Path.home() / ".dsh" / "chatgpt2api-image" / "source" / "data" / "accounts.json"
REMOTE = "/opt/relay-pool/data/accounts.json"


def main() -> int:
    accounts = json.loads(LOCAL_ACCOUNTS.read_text("utf-8"))
    print(f"local accounts: {len(accounts)}")
    for a in accounts:
        print(
            "  ",
            a.get("email") or "?",
            "quota=", a.get("quota"),
            "has_access=", bool(a.get("access_token")),
            "has_refresh=", bool(a.get("refresh_token")),
        )
    # refresh_accounts() only needs access_token; the relay refreshes it itself.
    slim = []
    for a in accounts:
        keep = {
            k: a[k]
            for k in (
                "access_token", "refresh_token", "email", "type", "status", "quota",
                "user_id", "source_type", "restore_at", "limits_progress", "proxy",
            )
            if k in a
        }
        slim.append(keep)

    cli = connect()
    try:
        sftp = cli.open_sftp()
        blob = json.dumps(slim, ensure_ascii=False, indent=2).encode("utf-8")
        with sftp.open(REMOTE, "w") as fh:
            fh.write(blob)
        sftp.chmod(REMOTE, 0o600)
        st = sftp.stat(REMOTE)
        sftp.close()
        print(f"wrote {REMOTE} ({st.st_size} bytes, mode 600)")
    finally:
        cli.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
