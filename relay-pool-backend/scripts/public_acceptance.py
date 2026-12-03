# -*- coding: utf-8 -*-
"""Full acceptance run from the user's PC, over the public platform edge.

Everything the user will actually do: open the console page, read accounts, list
models, and generate one real image through the remote relay.
"""
from __future__ import annotations

import base64
import json
import time
import urllib.request
from pathlib import Path

BASE = "http://eizq1497375.bohrium.tech:50001"
BASIC = "Basic " + base64.b64encode(b"relayadmin:Rl9xT5mKv2pQ").decode()


def op() -> urllib.request.OpenerDirector:
    return urllib.request.build_opener(urllib.request.ProxyHandler({}))


def call(path: str, headers: dict[str, str] | None = None, data: dict | None = None,
         timeout: int = 300) -> tuple[int, bytes]:
    body = json.dumps(data).encode() if data is not None else None
    req = urllib.request.Request(BASE + path, data=body, method="POST" if body else "GET")
    for k, v in (headers or {}).items():
        req.add_header(k, v)
    if body:
        req.add_header("Content-Type", "application/json")
    try:
        with op().open(req, timeout=timeout) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


def main() -> int:
    key = (Path.home() / ".dsh" / "chatgpt2api-image" / "admin-key").read_text("utf-8").strip()
    bearer = {"Authorization": "Bearer " + key}

    print("=== 1. 管理页面 ===")
    st, body = call("/relay/", {"Authorization": BASIC})
    html = body.decode("utf-8", "replace")
    title = html.split("<title>")[1].split("</title>")[0] if "<title>" in html else "?"
    print(f"  {BASE}/relay/ -> {st}, {len(body)} bytes, 标题「{title}」")
    print(f"  资源前缀已改写: {'/relay/_next/' in html},  残留旧路径: {html.count(chr(34) + '/_next/')}")

    print("=== 2. 账号 ===")
    st, body = call("/relay/api/accounts", bearer)
    d = json.loads(body) if st == 200 else {}
    items = d.get("items", [])
    print(f"  /relay/api/accounts -> {st}, {len(items)} 个账号, 总额度 {sum(a.get('quota') or 0 for a in items)}")
    for a in items:
        print(f"    {a.get('email')}  quota={a.get('quota')}  status={a.get('status')}")

    print("=== 3. 模型 ===")
    st, body = call("/relay/v1/models", bearer)
    models = [m["id"] for m in json.loads(body).get("data", [])] if st == 200 else []
    print(f"  /relay/v1/models -> {st}, {len(models)} 个模型")
    print(f"    含 gpt-image-2: {'gpt-image-2' in models}")

    print("=== 4. 生图（真实调用）===")
    t0 = time.time()
    st, body = call("/relay/v1/images/generations", bearer, {
        "model": "gpt-image-2",
        "prompt": "a blue ceramic teapot on a wooden table, soft window light, photorealistic",
        "n": 1, "size": "1024x1024",
    })
    if st == 200:
        item = (json.loads(body).get("data") or [{}])[0]
        b64 = item.get("b64_json") or ""
        print(f"  -> HTTP 200, {time.time() - t0:.1f}s, 图片 {len(b64) // 1024} KB")
        out = Path(r"E:\apps\project\dsh-test\dsh-plugin-canvas-workbench\remote_test.png")
        out.write_bytes(base64.b64decode(b64))
        print(f"  已保存: {out}")
    else:
        print(f"  -> HTTP {st}: {body[:200].decode('utf-8', 'replace')}")

    print("=== 5. 生成后额度 ===")
    st, body = call("/relay/api/accounts", bearer)
    for a in json.loads(body).get("items", []):
        print(f"    {a.get('email')}  quota={a.get('quota')}  ok={a.get('success')} fail={a.get('fail')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
