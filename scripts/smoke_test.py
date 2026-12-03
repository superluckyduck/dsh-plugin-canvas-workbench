#!/usr/bin/env python
"""End-to-end smoke test for the Canvas Workbench backend.

Exercises every registered endpoint against a running server, using only
temporary data that it cleans up afterwards.

    python scripts/smoke_test.py                       # default http://127.0.0.1:8192
    python scripts/smoke_test.py --base http://127.0.0.1:8192 --keep
"""
from __future__ import annotations

import argparse
import io
import json
import sys
import tempfile
from pathlib import Path

import httpx
from PIL import Image

PASS = "PASS"
FAIL = "FAIL"
SKIP = "SKIP"

results: list[tuple[str, str, str]] = []


def record(status: str, name: str, detail: str = "") -> None:
    results.append((status, name, detail))
    icon = {PASS: "ok  ", FAIL: "FAIL", SKIP: "skip"}[status]
    line = f"  [{icon}] {name}"
    if detail:
        line += f" — {detail}"
    print(line)


def check(name: str, fn) -> object | None:
    """Run fn(); PASS if it returns without raising, else FAIL."""
    try:
        out = fn()
        record(PASS, name)
        return out
    except AssertionError as exc:
        record(FAIL, name, str(exc))
    except Exception as exc:  # noqa: BLE001
        record(FAIL, name, f"{type(exc).__name__}: {exc}")
    return None


def expect(status: int, name: str, fn) -> object | None:
    def inner():
        r = fn()
        assert r.status_code == status, f"expected {status}, got {r.status_code}: {r.text[:200]}"
        return r
    return check(name, inner)


def png_bytes(size: tuple[int, int] = (64, 64), color=(200, 90, 60)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", size, color).save(buf, format="PNG")
    return buf.getvalue()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://127.0.0.1:8192")
    ap.add_argument("--keep", action="store_true", help="do not delete temp library/assets")
    args = ap.parse_args()
    base = args.base.rstrip("/")
    c = httpx.Client(base_url=base, timeout=60.0, trust_env=False)
    cleanup: dict[str, list[str]] = {"libraries": [], "prompts": [], "assets": [], "boards": [], "drafts": [], "upstreams": []}

    print(f"\n=== Canvas Workbench smoke test · {base}\n")

    # ---------------------------------------------------------------- health
    print("-- health & pages")
    h = expect(200, "GET /health", lambda: c.get("/health"))
    if h is not None:
        data = h.json()
        assert data.get("service") == "canvas-workbench", f"wrong service: {data.get('service')}"
        print(f"       data_home={data.get('data_home')}  upstreams={data.get('upstreams_count')}")

    for page in ("canvas", "panel", "editor", "gallery"):
        expect(200, f"GET /pages/{page}/", lambda p=page: c.get(f"/pages/{p}/"))

    # every local asset referenced by each page must exist
    def check_page_assets() -> None:
        import re
        missing: list[str] = []
        for page in ("canvas", "panel", "editor", "gallery"):
            html = c.get(f"/pages/{page}/").text
            refs = re.findall(r'(?:src|href)="([^"]+)"', html)
            for ref in refs:
                if ref.startswith(("http://", "https://", "data:", "#", "mailto:")):
                    continue
                if ref.startswith("/shared/"):
                    url = ref
                elif ref.startswith("/"):
                    url = ref
                else:
                    url = f"/pages/{page}/{ref}"
                r = c.get(url.split("?")[0])
                if r.status_code != 200:
                    missing.append(f"{page}:{ref} -> {r.status_code}")
        assert not missing, "; ".join(missing)
    check("page static assets resolve", check_page_assets)

    expect(302, "GET / (redirect)", lambda: c.get("/", follow_redirects=False))
    for alias in ("canvas", "panel", "editor", "gallery"):
        expect(302, f"GET /{alias} (redirect)", lambda a=alias: c.get(f"/{a}", follow_redirects=False))

    # ---------------------------------------------------------------- reads
    print("\n-- read endpoints")
    facets = expect(200, "GET /api/facets", lambda: c.get("/api/facets"))
    if facets is not None:
        assert facets.json()["items"], "facets empty"

    libs = expect(200, "GET /api/libraries", lambda: c.get("/api/libraries"))
    lib_items = libs.json()["items"] if libs is not None else []
    print(f"       {len(lib_items)} libraries")

    assets = expect(200, "GET /api/assets", lambda: c.get("/api/assets", params={"limit": 5}))
    first_asset = None
    if assets is not None:
        body = assets.json()
        assert body["items"], "no assets found (did you run import_legacy_assets.py?)"
    img = expect(200, "GET /api/assets?kind=image", lambda: c.get(
        "/api/assets", params={"kind": "image", "limit": 1}))
    if img is not None:
        items = img.json()["items"]
        assert items, "no image assets found"
        first_asset = items[0]
        assert first_asset["blob_sha"], "image asset has no blob_sha"

    for q in (
        {"kind": "image", "limit": 2},
        {"kind": "text", "limit": 2},
        {"facet": "garment", "limit": 2},
        {"library_id": "lib_pose", "limit": 2},
        {"q": "夏", "limit": 2},
        {"category_name": "站姿", "limit": 2},
    ):
        expect(200, f"GET /api/assets {q}", lambda qq=q: c.get("/api/assets", params=qq))

    if first_asset:
        aid = first_asset["id"]
        expect(200, "GET /api/assets/{id}", lambda: c.get(f"/api/assets/{aid}"))
        expect(404, "GET /api/assets/{bad}", lambda: c.get("/api/assets/ast_missing"))

        sha = first_asset["blob_sha"]
        for suffix, expect_ct in (
            ("", first_asset["mime"]),
            ("/thumb", "image/webp"),
            ("/preview", "image/webp"),
            ("/download", None),
            ("/meta", "application/json"),
        ):
            def blob_check(suffix=suffix, expect_ct=expect_ct, sha=sha):
                r = c.get(f"/api/blobs/{sha}{suffix}")
                assert r.status_code == 200, f"{r.status_code}"
                if expect_ct:
                    assert r.headers["content-type"].startswith(expect_ct), f"ctype={r.headers['content-type']}"
                assert len(r.content) > 0, "empty body"
                return r
            check(f"GET /api/blobs/{{sha}}{suffix or ' (raw)'}", blob_check)

        def zip_check():
            r = c.post("/api/history/zip", json={"blob_shas": [sha]})
            assert r.status_code == 200, f"{r.status_code}: {r.text[:120]}"
            assert r.content[:2] == b"PK", "not a zip"
        check("POST /api/history/zip", zip_check)

    expect(200, "GET /api/tags", lambda: c.get("/api/tags"))
    expect(200, "GET /api/catalog", lambda: c.get("/api/catalog"))
    samples = expect(200, "GET /api/catalog/samples", lambda: c.get("/api/catalog/samples"))

    def catalog_preview():
        """Preview images are downloaded lazily; assert the route agrees with progress."""
        data = samples.json() if samples is not None else {}
        total = int(data.get("total") or 0)
        have = int(data.get("have") or 0)
        assert total > 0, "catalog declares no preview images"
        if have == 0:
            raise AssertionError("no preview downloaded yet (skipped route check)")
        cat = c.get("/api/catalog").json()
        first = next(
            (it for kind in ("styles", "layouts", "colors") for it in cat.get(kind) or [] if it.get("img_url")),
            None,
        )
        assert first is not None, "catalog items lost img_url"
        r = c.get(first["img_url"])
        assert r.status_code == 200, f"{first['img_url']} -> {r.status_code}"
        assert r.content[:4] in (b"RIFF", b"\x89PNG", b"\xff\xd8\xff"), "preview is not an image"
        r404 = c.get("/api/catalog/img/individual/ZZ/NOPE-000.webp")
        assert r404.status_code == 404, f"missing preview should 404, got {r404.status_code}"
    check("GET /api/catalog/img/<rel>", catalog_preview)
    expect(200, "POST /api/catalog/samples/sync", lambda: c.post("/api/catalog/samples/sync"))
    expect(200, "GET /api/settings", lambda: c.get("/api/settings"))
    expect(200, "GET /api/storage/stats", lambda: c.get("/api/storage/stats"))
    expect(200, "GET /api/upstreams", lambda: c.get("/api/upstreams"))
    expect(200, "GET /api/upstreams/schemas", lambda: c.get("/api/upstreams/schemas"))
    expect(200, "GET /api/history", lambda: c.get("/api/history"))
    expect(200, "GET /api/jobs", lambda: c.get("/api/jobs"))
    expect(200, "GET /api/boards", lambda: c.get("/api/boards"))
    expect(200, "GET /api/drafts", lambda: c.get("/api/drafts"))
    expect(200, "GET /api/prompts", lambda: c.get("/api/prompts"))
    expect(200, "GET /v1/models", lambda: c.get("/v1/models"))

    # ---------------------------------------------------------------- libraries
    print("\n-- library & category lifecycle")
    lib = expect(200, "POST /api/libraries", lambda: c.post("/api/libraries", json={
        "name": "冒烟测试库", "facet": "general", "description": "smoke"}))
    if lib is None:
        record(FAIL, "abort", "cannot create a library; the rest of the write tests need one")
        return 1

    lib_id = lib.json()["item"]["id"]
    cleanup["libraries"].append(lib_id)

    expect(200, "PATCH /api/libraries/{id}", lambda: c.patch(
        f"/api/libraries/{lib_id}", json={"description": "smoke patched"}))
    cat = expect(200, "POST /api/libraries/{id}/categories", lambda: c.post(
        f"/api/libraries/{lib_id}/categories", json={"name": "冒烟分类"}))
    cat_id = cat.json()["item"]["id"] if cat is not None else None

    # ---------------------------------------------------------------- blobs & assets
    print("\n-- blob upload & asset lifecycle")
    blob = expect(200, "POST /api/blobs (multipart)", lambda: c.post(
        "/api/blobs", files={"file": ("smoke.png", png_bytes(), "image/png")}))
    sha = blob.json()["blob"]["sha256"] if blob is not None else None

    if sha:
        def data_url_upload():
            import base64
            du = "data:image/png;base64," + base64.b64encode(png_bytes(color=(30, 120, 200))).decode()
            r = c.post("/api/blobs", json={"data_url": du, "filename": "smoke2.png"})
            assert r.status_code == 200, f"{r.status_code}: {r.text[:120]}"
            assert r.json()["blob"]["sha256"], "no sha"
            return r
        check("POST /api/blobs (data_url)", data_url_upload)

        expect(200, "POST /api/assets/from-blob", lambda: c.post("/api/assets/from-blob", json={
            "library_id": lib_id, "blob_sha": sha, "title": "冒烟入库",
            "categories": ["冒烟分类"], "tags": ["smoke"]}))

        up = expect(200, "POST /api/assets/upload", lambda: c.post(
            "/api/assets/upload",
            files={"file": ("up.png", png_bytes(color=(90, 200, 90)), "image/png")},
            data={"library_id": lib_id, "title": "冒烟上传", "tags": "smoke,upload"}))
        if up is not None:
            up_id = up.json()["item"]["id"]
            cleanup["assets"].append(up_id)
            expect(200, "PATCH /api/assets/{id}", lambda: c.patch(
                f"/api/assets/{up_id}", json={"title": "冒烟上传(改)", "tags": ["smoke"]}))
            expect(200, "POST /api/assets/delete", lambda: c.post(
                "/api/assets/delete", json={"ids": [up_id]}))
            expect(200, "GET /api/assets?deleted=true", lambda: c.get(
                "/api/assets", params={"deleted": True, "limit": 5}))
            expect(200, "POST /api/assets/restore", lambda: c.post(
                "/api/assets/restore", json={"ids": [up_id]}))
            expect(200, "POST /api/assets/purge", lambda: c.post(
                "/api/assets/purge", json={"ids": [up_id]}))

        txt = expect(200, "POST /api/assets/text", lambda: c.post("/api/assets/text", json={
            "library_id": lib_id, "title": "冒烟文本", "text_content": "一段提示词",
            "categories": ["冒烟分类"], "tags": ["smoke"]}))
        if txt is not None:
            cleanup["assets"].append(txt.json()["item"]["id"])

        tmpdir = Path(tempfile.mkdtemp(prefix="cw_smoke_"))
        (tmpdir / "sub1").mkdir()
        (tmpdir / "sub1" / "a.png").write_bytes(png_bytes(color=(10, 10, 10)))
        (tmpdir / "b.png").write_bytes(png_bytes(color=(250, 250, 250)))
        imp = expect(200, "POST /api/libraries/{id}/import-folder", lambda: c.post(
            f"/api/libraries/{lib_id}/import-folder",
            json={"folder_path": str(tmpdir), "category_from_subfolder": True,
                  "extra_tags": ["smoke"]}))
        if imp is not None:
            body = imp.json()
            assert body.get("imported", 0) >= 2, f"imported={body}"
            print(f"       imported={body.get('imported')} skipped={body.get('skipped')}")

    # ---------------------------------------------------------------- prompts
    print("\n-- prompts & composer")
    pr = expect(200, "POST /api/prompts", lambda: c.post("/api/prompts", json={
        "title": "冒烟模板", "body": "一位{{who|女士}}站在{{place}}，{{style|柔和}}光线", "kind": "image"}))
    if pr is not None:
        pid = pr.json()["item"]["id"]
        cleanup["prompts"].append(pid)
        expect(200, "GET /api/prompts/{id}", lambda: c.get(f"/api/prompts/{pid}"))
        expect(200, "PATCH /api/prompts/{id}", lambda: c.patch(
            f"/api/prompts/{pid}", json={"body": "一位{{who|女士}}站在{{place}}，{{style|柔和}}光线，高清"}))
        expect(200, "GET /api/prompts/{id}/versions", lambda: c.get(f"/api/prompts/{pid}/versions"))

    def render_check():
        r = c.post("/api/prompts/render", json={
            "body": "一位{{who|女士}}站在{{place}}", "variables": {"place": "海边"}})
        assert r.status_code == 200, f"{r.status_code}: {r.text[:150]}"
        out = r.json()
        assert out["rendered"] == "一位女士站在海边", f"rendered={out['rendered']}"
        names = {v["name"] for v in out["vars"]}
        assert names >= {"who", "place"}, f"vars={out['vars']}"
    check("POST /api/prompts/render", render_check)

    def compose_check():
        r = c.post("/api/panel/compose", json={
            "copy_text": "春季新款连衣裙上新", "title": "春季上新",
            "style_id": "", "layout_id": "", "color_id": "",
            "mode": "graphic-text", "ratio": "3:4"})
        assert r.status_code == 200, f"{r.status_code}: {r.text[:200]}"
        p = r.json()["prompt"]
        assert len(p) > 40, f"prompt too short: {p!r}"
        print(f"       composed {len(p)} chars")
    check("POST /api/panel/compose", compose_check)

    def split_check():
        r = c.post("/api/panel/split", json={
            "text": "第一张：春季上新主图。\n第二张：连衣裙细节特写。\n第三张：搭配场景展示。",
            "max_cards": 6})
        assert r.status_code == 200, f"{r.status_code}: {r.text[:150]}"
        cards = r.json()["cards"]
        assert isinstance(cards, list) and cards, f"cards={cards}"
        print(f"       {len(cards)} cards")
    check("POST /api/panel/split", split_check)

    # ---------------------------------------------------------------- boards & drafts
    print("\n-- boards & drafts")
    bd = expect(200, "POST /api/boards", lambda: c.post("/api/boards", json={
        "title": "冒烟画布", "content": {"nodes": [{"id": "n1"}], "edges": []}}))
    if bd is not None:
        bid = bd.json()["item"]["id"]
        cleanup["boards"].append(bid)
        got = expect(200, "GET /api/boards/{id}", lambda: c.get(f"/api/boards/{bid}"))
        if got is not None:
            assert got.json()["item"]["content"]["nodes"][0]["id"] == "n1", "content roundtrip failed"

    dr = expect(200, "POST /api/drafts", lambda: c.post("/api/drafts", json={
        "title": "冒烟草稿", "payload": {"copy": "hello"}}))
    if dr is not None:
        did = dr.json()["item"]["id"]
        cleanup["drafts"].append(did)
        expect(200, "GET /api/drafts/{id}", lambda: c.get(f"/api/drafts/{did}"))

    # ---------------------------------------------------------------- settings
    print("\n-- settings & upstreams")
    old = c.get("/api/settings").json()["settings"]
    expect(200, "PATCH /api/settings", lambda: c.patch(
        "/api/settings", json={"default_ratio": "3:4"}))
    assert c.get("/api/settings").json()["settings"].get("default_ratio") == "3:4", "settings not persisted"

    up = expect(200, "POST /api/upstreams", lambda: c.post("/api/upstreams", json={
        "name": "冒烟上游", "adapter_type": "openai",
        "base_url": "http://127.0.0.1:9/v1", "api_key": "sk-smoke",
        "default_image_model": "gpt-image-1", "default_text_model": "gpt-4o-mini",
        "config": {}}))
    if up is not None:
        uid = up.json()["item"]["id"]
        cleanup["upstreams"].append(uid)
        assert "sk-smoke" not in json.dumps(c.get("/api/upstreams").json()), "api_key leaked in list!"
        expect(200, "PATCH /api/upstreams/{id}", lambda: c.patch(
            f"/api/upstreams/{uid}", json={"default_image_model": "gpt-image-2"}))
        expect(200, "POST /api/upstreams/{id}/default", lambda: c.post(f"/api/upstreams/{uid}/default"))

        def test_upstream_check():
            r = c.post(f"/api/upstreams/{uid}/test", timeout=40.0)
            assert r.status_code == 200, f"{r.status_code}: {r.text[:200]}"
            body = r.json()
            assert body.get("ok") is False, f"expected failure against a dead port, got {body}"
            assert body.get("message"), "no message"
            print(f"       graceful failure: {body.get('message')[:80]}")
            return r
        check("POST /api/upstreams/{id}/test (dead port)", test_upstream_check)

        def sync_check():
            r = c.post(f"/api/upstreams/{uid}/sync-models", timeout=40.0)
            assert r.status_code in (200, 502), f"{r.status_code}: {r.text[:200]}"
            if r.status_code == 502:
                assert r.json().get("detail"), "no detail"
            return r
        check("POST /api/upstreams/{id}/sync-models", sync_check)

        def models_v1():
            r = c.get("/v1/models")
            assert r.status_code == 200
            ids = [m["id"] for m in r.json()["data"]]
            assert "gpt-image-2" in ids, f"models={ids[:5]}"
        check("GET /v1/models reflects upstream models", models_v1)

    # ---------------------------------------------------------------- jobs & generation guards
    print("\n-- generation guards (no reachable upstream)")
    def gen_guard():
        r = c.post("/api/generate", json={"prompt": "test", "upstream_id": "up_missing"}, timeout=40.0)
        assert r.status_code in (502, 400), f"{r.status_code}: {r.text[:200]}"
        assert r.json().get("detail"), "no detail message"
    check("POST /api/generate (bad upstream -> graceful)", gen_guard)

    def batch_empty():
        r = c.post("/api/generate/batch", json={"items": []})
        assert r.status_code == 400, f"{r.status_code}"
    check("POST /api/generate/batch (empty -> 400)", batch_empty)

    def job_404():
        r = c.get("/api/jobs/job_missing")
        assert r.status_code == 404, f"{r.status_code}"
    check("GET /api/jobs/{bad} -> 404", job_404)

    def polish_guard():
        # 文案润色走 DSH 自己的模型（不是生图上游）：成功返回 200，
        # 没有配置模型/通道未就绪时返回 400（NO_MODEL / NO_BRIDGE），上游异常才 502。
        r = c.post("/api/polish", json={"prompt": "一位少女"}, timeout=200.0)
        assert r.status_code in (200, 400, 502), f"{r.status_code}: {r.text[:200]}"
        if r.status_code == 200:
            data = r.json()
            assert data.get("polished"), "polished is empty"
            assert data.get("provider"), "provider missing"
    check("POST /api/polish (DSH model -> ok or graceful)", polish_guard)

    def dsh_models_guard():
        r = c.get("/api/dsh/models", timeout=60.0)
        assert r.status_code in (200, 400, 502), f"{r.status_code}: {r.text[:200]}"
        if r.status_code == 200:
            data = r.json()
            assert isinstance(data.get("providers"), list), "providers is not a list"
            assert "default" in data, "default missing"
    check("GET /api/dsh/models (DSH catalog -> ok or graceful)", dsh_models_guard)

    def v1_edits_guard():
        r = c.post("/v1/images/edits",
                   files={"image": ("a.png", png_bytes(), "image/png")},
                   data={"prompt": "test", "upstream_id": "up_missing"}, timeout=40.0)
        assert r.status_code in (400, 502), f"{r.status_code}: {r.text[:200]}"
    check("POST /v1/images/edits (bad upstream -> graceful)", v1_edits_guard)

    # ---------------------------------------------------------------- cleanup
    if not args.keep:
        print("\n-- cleanup")
        for uid in cleanup["upstreams"]:
            c.delete(f"/api/upstreams/{uid}")
        for bid in cleanup["boards"]:
            c.delete(f"/api/boards/{bid}")
        for did in cleanup["drafts"]:
            c.delete(f"/api/drafts/{did}")
        for pid in cleanup["prompts"]:
            c.delete(f"/api/prompts/{pid}")
        if cat_id:
            c.delete(f"/api/categories/{cat_id}")
        for lid in cleanup["libraries"]:
            c.delete(f"/api/libraries/{lid}")
        if old:
            c.patch("/api/settings", json={"default_ratio": old.get("default_ratio") or "3:4"})
        record(PASS, "cleanup")

    # ---------------------------------------------------------------- summary
    total = len(results)
    failed = [r for r in results if r[0] == FAIL]
    skipped = [r for r in results if r[0] == SKIP]
    print(f"\n=== {total - len(failed) - len(skipped)}/{total} passed, {len(failed)} failed, {len(skipped)} skipped")
    if failed:
        print("\nfailures:")
        for _, name, detail in failed:
            print(f"  - {name}: {detail}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
