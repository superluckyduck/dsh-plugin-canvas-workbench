# -*- coding: utf-8 -*-
"""Start the local relay pool (chatgpt2api-image) on 127.0.0.1:38651.

Why this file exists: the relay refuses to boot when `auth-key` is empty, and its
own admin web UI is not built in this checkout (no `source/web_dist`). So the
canonical startup path is this launcher: it injects CHATGPT2API_AUTH_KEY from
`admin-key`, waits for the port, and leaves a log behind.

Usage:
    python scripts/start_pool.py            # start (no-op if already listening)
    python scripts/start_pool.py --status   # report listener + account/key counts
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

POOL_DIR = Path.home() / ".dsh" / "chatgpt2api-image"
SOURCE_DIR = POOL_DIR / "source"
PYTHON = SOURCE_DIR / ".venv" / "Scripts" / "python.exe"
ADMIN_KEY_FILE = POOL_DIR / "admin-key"
LOG_FILE = POOL_DIR / "pool-service.log"
PID_FILE = POOL_DIR / "pool-service.pid"
HOST, PORT = "127.0.0.1", 38651
BASE = f"http://{HOST}:{PORT}"


def admin_key() -> str:
    if not ADMIN_KEY_FILE.exists():
        return ""
    return ADMIN_KEY_FILE.read_text("utf-8").strip()


def call(path: str, method: str = "GET", body: dict | None = None) -> dict:
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(
        BASE + path,
        data=data,
        method=method,
        headers={
            "Authorization": f"Bearer {admin_key()}",
            "Content-Type": "application/json",
        },
    )
    with urllib.request.urlopen(req, timeout=15) as res:
        return json.loads(res.read().decode("utf-8") or "{}")


def is_listening() -> bool:
    try:
        with urllib.request.urlopen(BASE + "/api/accounts", timeout=4) as _:
            return True
    except urllib.error.HTTPError:
        return True  # answered, just unauthorised
    except Exception:
        return False


def status() -> int:
    live = is_listening()
    print(f"listener {BASE}: {'UP' if live else 'DOWN'}")
    if not live:
        return 1
    poisoned = os.environ.get("SSL_CERT_FILE")
    if poisoned:
        print(f"WARNING SSL_CERT_FILE is set in this shell ({poisoned});")
        print("        a freshly started relay would inherit it and fail all HTTPS. start_pool.py strips it.")
    try:
        accounts = call("/api/accounts").get("items", [])
        keys = call("/api/auth/users").get("items", [])
        print(f"accounts={len(accounts)} user_keys={len(keys)}")
        for a in accounts:
            email = a.get("email") or a.get("account_id") or (a.get("user_id") or "?")
            print(
                f"  account: {email} status={a.get('status')} type={a.get('type')} "
                f"quota={a.get('quota')} restore_at={a.get('restore_at')} "
                f"refresh_err={a.get('last_refresh_error')}"
            )
        for k in keys:
            print("  key:", k.get("name"), k.get("id"), "enabled=", k.get("enabled"))
    except Exception as exc:  # pragma: no cover - diagnostic path
        print("query failed:", exc)
        return 1
    return 0


def start() -> int:
    if is_listening():
        print("already listening on", BASE)
        return 0
    key = admin_key()
    if not key:
        print("admin-key missing:", ADMIN_KEY_FILE)
        return 2
    if not PYTHON.exists():
        print("relay venv missing:", PYTHON)
        return 2
    env = dict(os.environ, CHATGPT2API_AUTH_KEY=key, PYTHONIOENCODING="utf-8")
    # A foreign project (content-production-mcp) exports SSL_CERT_FILE pointing at a
    # SINGLE self-signed cert. Python then replaces its whole trust store with that one
    # file, so every OpenAI HTTPS call dies with "unable to get local issuer certificate"
    # (curl 60). refresh_accounts() swallows TLS errors, so the symptom is a silent
    # "quota 0 / cannot fetch quota / cannot generate". Drop it: certifi is correct.
    env.pop("SSL_CERT_FILE", None)
    env.pop("SSL_CERT_DIR", None)
    log = open(LOG_FILE, "ab")
    proc = subprocess.Popen(
        [str(PYTHON), "-m", "uvicorn", "main:app", "--host", HOST, "--port", str(PORT), "--log-level", "info"],
        cwd=str(SOURCE_DIR),
        stdout=log,
        stderr=subprocess.STDOUT,
        env=env,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    PID_FILE.write_text(str(proc.pid), "utf-8")
    print("spawned pid", proc.pid, "->", LOG_FILE)
    for _ in range(40):  # <= 10s, short fixed interval
        if is_listening():
            log.flush()
            print("listening on", BASE, "log_bytes=", LOG_FILE.stat().st_size)
            return 0
        if proc.poll() is not None:
            print("relay exited early, code", proc.returncode)
            print(LOG_FILE.read_text("utf-8", errors="replace")[-1200:])
            return 3
        time.sleep(0.25)
    print("timeout waiting for", BASE)
    return 4


if __name__ == "__main__":
    if "--status" in sys.argv:
        raise SystemExit(status())
    raise SystemExit(start())
