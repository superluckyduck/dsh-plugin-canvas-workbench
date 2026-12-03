"""One-shot probe: POST /v1/images/generations and summarize the RAW upstream JSON.

Diagnoses "上游返回成功但未包含图像数据": we need to see what the gateway actually
returns (shape of `data`, error objects inside a 200, task envelopes...).
Prints a structural summary first, then a truncated raw dump.
"""
from __future__ import annotations

import json
import os
import sqlite3
import sys
import time
from pathlib import Path

import httpx

HOME = Path(os.environ.get("DSH_CANVAS_WORKBENCH_HOME") or (Path.home() / ".dsh" / "canvas-workbench"))
DB = HOME / "workbench.sqlite3"


def load_upstream() -> dict:
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    row = con.execute(
        "SELECT * FROM upstreams ORDER BY is_default DESC, created_at ASC LIMIT 1"
    ).fetchone()
    con.close()
    return dict(row)


def shape(value, depth: int = 0) -> str:
    if depth > 3:
        return "<deep>"
    if isinstance(value, dict):
        parts = []
        for k, v in value.items():
            parts.append(f"{k}: {shape(v, depth + 1)}")
        return "{" + ", ".join(parts) + "}"
    if isinstance(value, list):
        if not value:
            return "[]"
        head = shape(value[0], depth + 1)
        return f"[{len(value)}x {head}]"
    if isinstance(value, str):
        return f"str(len={len(value)})"
    return type(value).__name__


def main() -> int:
    model = sys.argv[1] if len(sys.argv) > 1 else ""
    prompt = sys.argv[2] if len(sys.argv) > 2 else "a red apple on a white table, product photo"
    size = sys.argv[3] if len(sys.argv) > 3 else "1024x1024"
    up = load_upstream()
    base = (up["base_url"] or "").rstrip("/")
    if not base.endswith("/v1"):
        base += "/v1"
    model = model or up["default_image_model"]
    headers = {"Authorization": f"Bearer {up['api_key']}", "Content-Type": "application/json"}
    body = {"model": model, "prompt": prompt, "n": 1, "size": size}
    print(f"POST {base}/images/generations  model={model} size={size}")
    t0 = time.perf_counter()
    with httpx.Client(timeout=180.0, follow_redirects=True, trust_env=False) as c:
        r = c.post(f"{base}/images/generations", headers=headers, json=body)
        ms = int((time.perf_counter() - t0) * 1000)
        print("HTTP", r.status_code, "| content-type:", r.headers.get("content-type"), "|", ms, "ms", "| bytes:", len(r.content))
        text = r.text
        try:
            data = r.json()
        except Exception:
            print("NON-JSON BODY HEAD:")
            print(text[:3000])
            return 0
        print("SHAPE:", shape(data))
        print("TOP-LEVEL KEYS:", list(data.keys()) if isinstance(data, dict) else type(data))
        items = data.get("data") or data.get("results") or data.get("images") or []
        print("ITEM COUNT:", len(items) if isinstance(items, list) else f"dict:{list(items.keys())}")
        if isinstance(items, list):
            for i, it in enumerate(items[:4]):
                if isinstance(it, dict):
                    print(f"  item[{i}] keys:", list(it.keys()))
                    for k, v in it.items():
                        if isinstance(v, str) and len(v) > 80:
                            print(f"    {k}: <str len={len(v)}>")
                        else:
                            print(f"    {k}: {v!r}")
                else:
                    print(f"  item[{i}]:", type(it).__name__, str(it)[:200])
        for k in ("error", "message", "detail", "diagnosis", "status", "task_id"):
            if isinstance(data, dict) and k in data:
                print(f"!! {k}:", json.dumps(data[k], ensure_ascii=False)[:800])
        if not items:
            print("RAW BODY (truncated):")
            print(text[:4000])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
