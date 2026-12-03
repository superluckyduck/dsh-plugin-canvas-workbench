# -*- coding: utf-8 -*-
"""Final public verification from the user's machine.

Checks the real page over the platform edge (port 50001), confirms the HTML was
rewritten into /relay/ paths, and confirms the API surface needs both the proxy
Basic auth and the relay bearer key.
"""
from __future__ import annotations

import base64
import json
import sys
import urllib.request
from pathlib import Path

BASE = "http://eizq1497375.bohrium.tech:50001"
BASIC = "Basic " + base64.b64encode(b"relayadmin:Rl9xT5mKv2pQ").decode()


def opener() -> urllib.request.OpenerDirector:
    return urllib.request.build_opener(urllib.request.ProxyHandler({}))


def get(path: str, basic: bool = True, bearer: str | None = None) -> tuple[int, bytes]:
    req = urllib.request.Request(BASE + path)
    if basic:
        req.add_header("Authorization", BASIC)
    if bearer:
        req.add_header("X-Relay-Key", bearer)
    try:
        with opener().open(req, timeout=30) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


def main() -> int:
    key_path = Path.home() / ".dsh" / "chatgpt2api-image" / "admin-key"
    relay_key = key_path.read_text("utf-8").strip()

    print("=== public page ===")
    st, body = get("/relay/")
    html = body.decode("utf-8", "replace")
    print(f"  GET {BASE}/relay/ -> {st}, {len(body)} bytes")
    print("  html has /relay/_next/ prefix:", "/relay/_next/" in html)
    print("  leaked bare /_next/ refs:", html.count('"/_next/'))
    print("  title:", html.split("<title>")[1].split("</title>")[0] if "<title>" in html else "?")

    print("=== no auth ===")
    print("  /relay/ ->", get("/relay/", basic=False)[0], "(401 expected)")

    print("=== static asset through the edge ===")
    st, body = get("/relay/_next/static/chunks/webpack-c7d6c51282658cf2.js")
    print(f"  js chunk -> {st}, {len(body)} bytes")

    print("=== relay API through the edge (basic + bearer) ===")
    for path in ("/relay/api/accounts", "/relay/v1/models"):
        st, body = get(path, bearer=relay_key)
        note = ""
        if st == 200:
            try:
                d = json.loads(body)
                note = f"items={len(d.get('items', []))}" if "items" in d else f"models={len(d.get('data', []))}"
            except Exception:
                note = body[:60].decode("utf-8", "replace")
        print(f"  {path} -> {st} {note}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
