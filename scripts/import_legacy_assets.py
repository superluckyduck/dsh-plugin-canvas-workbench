#!/usr/bin/env python
"""Import every usable legacy asset into the unified Canvas Workbench library.

Sources (all read-only, nothing is moved or deleted):

  huanzhuang/assets/img/*.webp         1515 costume reference images + 13 categories
  zishi/ai-pose-gallery-zh/img/*.png    642 pose reference images + 13 categories
  canvas-studio/celebrity_asset_library   63 cropped portrait cells
  canvas-studio/.library-data/**          10 previously uploaded images
  canvas-studio/.local-dev/scenes.json   230 Chinese scene prompts (text assets)
  canvas-studio/.local-dev/*sticker*batch.json  40 sticker prompts (text assets)

Usage:
    python scripts/import_legacy_assets.py                # import everything
    python scripts/import_legacy_assets.py --only pose    # one source
    python scripts/import_legacy_assets.py --dry-run      # scan only
    python scripts/import_legacy_assets.py --limit 50     # cap per source
    python scripts/import_legacy_assets.py --root "D:/old-assets"
"""
from __future__ import annotations

import argparse
import json
import re
import sqlite3
import sys
import time
from pathlib import Path
from typing import Any, Callable, Iterable

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "server"))

from core.blobs import save_file  # noqa: E402
from core.db import connect  # noqa: E402
from services import assets_svc  # noqa: E402

DEFAULT_ROOT = Path(r"E:\apps\project\edgeever-dev")

# deterministic library ids so re-runs update instead of duplicating
LIB_COSTUME = "lib_costume"
LIB_POSE = "lib_pose"
LIB_PERSON = "lib_person"
LIB_UPLOAD = "lib_upload"
LIB_SCENE = "lib_scene"
LIB_STICKER = "lib_sticker"

# 胸部导向或性感大胆的姿势批次不再导入；普通「胸前比心」等日常手势不在此列。
DENY_LEGACY_POSE_ORIGIN_PREFIXES = (
    "zishi:full_single_P003_", "zishi:full_single_P011_",
    "zishi:full_single_P022_", "zishi:full_single_P059_",
    "zishi:full_single_P078_", "zishi:upper80v2_P024_",
)


# ---------------------------------------------------------------- helpers

def existing_origins() -> set[str]:
    """Every legacy_origin already imported (idempotent re-runs)."""
    con = connect()
    try:
        rows = con.execute(
            "SELECT meta_json FROM assets WHERE meta_json LIKE '%legacy_origin%'"
        ).fetchall()
    finally:
        con.close()
    out: set[str] = set()
    for r in rows:
        try:
            meta = json.loads(r["meta_json"] or "{}")
        except Exception:
            continue
        origin = str(meta.get("legacy_origin") or "")
        if origin:
            out.add(origin)
    return out


class Stats:
    def __init__(self) -> None:
        self.imported = 0
        self.skipped = 0
        self.missing = 0
        self.failed = 0
        self.started = time.time()

    def report(self, label: str) -> None:
        dur = time.time() - self.started
        print(
            f"  [{label}] imported={self.imported} skipped={self.skipped} "
            f"missing={self.missing} failed={self.failed} ({dur:.1f}s)"
        )


Row = dict[str, Any]


def import_images(
    library: dict[str, Any],
    rows: Iterable[Row],
    *,
    facet: str,
    seen: set[str],
    dry_run: bool,
    limit: int | None,
    label: str,
) -> Stats:
    stats = Stats()
    started = time.time()
    for idx, row in enumerate(rows):
        if limit and idx >= limit:
            break
        origin = row["origin"]
        if origin in seen or (facet == "pose" and origin.startswith(DENY_LEGACY_POSE_ORIGIN_PREFIXES)):
            stats.skipped += 1
            continue
        path: Path = row["path"]
        if not path.exists():
            stats.missing += 1
            continue
        if dry_run:
            stats.imported += 1
            continue
        try:
            binfo = save_file(path)
            assets_svc.create_asset(
                library_id=library["id"],
                title=row["title"],
                kind="image",
                facet=row.get("facet") or facet,
                description=row.get("description", ""),
                blob_info=binfo,
                categories=row.get("categories") or [],
                tags=row.get("tags") or [],
                meta={"legacy_origin": origin, "legacy_path": str(path)},
            )
            stats.imported += 1
            seen.add(origin)
        except Exception as exc:  # keep going, report at the end
            stats.failed += 1
            print(f"    ! {origin}: {exc}")
        if stats.imported and stats.imported % 200 == 0:
            rate = stats.imported / max(1e-6, time.time() - started)
            print(f"    … {stats.imported} done ({rate:.1f}/s)")
    return stats


def import_texts(
    library: dict[str, Any],
    rows: Iterable[Row],
    *,
    facet: str,
    seen: set[str],
    dry_run: bool,
    limit: int | None,
) -> Stats:
    stats = Stats()
    for idx, row in enumerate(rows):
        if limit and idx >= limit:
            break
        origin = row["origin"]
        if origin in seen:
            stats.skipped += 1
            continue
        if dry_run:
            stats.imported += 1
            continue
        try:
            assets_svc.create_asset(
                library_id=library["id"],
                title=row["title"],
                kind="text",
                facet=row.get("facet") or facet,
                description=row.get("description", ""),
                text_content=row.get("text_content", ""),
                categories=row.get("categories") or [],
                tags=row.get("tags") or [],
                meta={"legacy_origin": origin},
            )
            stats.imported += 1
            seen.add(origin)
        except Exception as exc:
            stats.failed += 1
            print(f"    ! {origin}: {exc}")
    return stats


def read_js_array(src: Path, var: str = "const D=") -> list[dict[str, Any]]:
    """Extract a JS array literal assigned to `var` without running any JS."""
    text = src.read_text(encoding="utf-8")
    at = text.find(var)
    if at < 0:
        raise RuntimeError(f"{src.name}: cannot find `{var}`")
    bracket = text.find("[", at)
    if bracket < 0:
        raise RuntimeError(f"{src.name}: cannot find array start")
    decoder = json.JSONDecoder()
    data, _ = decoder.raw_decode(text[bracket:])
    return data


# ---------------------------------------------------------------- sources

def src_costume(root: Path) -> tuple[dict[str, Any], list[Row]]:
    """1515 outfit references, 13 Japanese/Chinese seasonal categories."""
    base = root / "huanzhuang"
    items = read_js_array(base / "data.js")
    lib = {"name": "服装灵感", "facet": "garment", "id": LIB_COSTUME,
           "description": "来自 huanzhuang 的 1515 张服装参考图，按季节与风格分为 13 类。"}
    rows: list[Row] = []
    for it in items:
        iid = str(it.get("id") or "").strip()
        if not iid:
            continue
        rel = str(it.get("画像") or f"img/{iid}.webp")
        cat = str(it.get("カテゴリ") or "").strip()
        keyword = str(it.get("キーワード") or "").strip()
        rows.append({
            "origin": f"huanzhuang:{iid}",
            "path": base / "assets" / rel,
            "title": iid,
            "description": keyword,
            "categories": [cat] if cat else [],
            "tags": [t for t in ("服装", "huanzhuang", cat) if t],
        })
    return lib, rows


def src_pose(root: Path) -> tuple[dict[str, Any], list[Row]]:
    """642 pose references grouped by 13 pose categories and 3 body systems."""
    base = root / "zishi" / "ai-pose-gallery-zh"
    data = json.loads((base / "data" / "pose-zh.json").read_text(encoding="utf-8"))
    lib = {"name": "姿势参考", "facet": "pose", "id": LIB_POSE,
           "description": "来自 zishi 姿势库的 642 张参考图，按姿势分类与画面体系归类。"}
    rows: list[Row] = []
    for it in data:
        pid = str(it.get("id") or "").strip()
        if not pid:
            continue
        num = str(it.get("姿势编号") or "").strip()
        name = str(it.get("姿势名称") or "").strip()
        cat = str(it.get("分类") or "").strip()
        system = str(it.get("体系") or "").strip()
        angle = str(it.get("角度") or "").strip()
        search = str(it.get("检索") or "").strip()
        title = " ".join(p for p in (num, name) if p) or pid
        rows.append({
            "origin": f"zishi:{pid}",
            "path": base / str(it.get("原图") or f"img/{pid}.png"),
            "title": title,
            "description": search or f"{system} {cat} {name} {angle}".strip(),
            "categories": [cat] if cat else [],
            "tags": [t for t in ("姿势", "zishi", system, angle) if t],
        })
    return lib, rows


def src_person(root: Path) -> tuple[dict[str, Any], list[Row]]:
    """63 cropped portrait cells from the nine-grid batches."""
    base = root / "canvas-studio" / "celebrity_asset_library"
    manifest = json.loads((base / "manifest.json").read_text(encoding="utf-8"))
    lib = {"name": "人物参考", "facet": "person", "id": LIB_PERSON,
           "description": "从九宫格人像批次裁切出的单人肖像素材，按批次归类。"}
    rows: list[Row] = []
    for it in manifest.get("items") or []:
        rel = str(it.get("file") or "").strip()
        if not rel:
            continue
        grid = str(it.get("grid") or "").strip()
        batch = str(it.get("batch") or "").strip()
        row_no, col_no = it.get("row"), it.get("col")
        rows.append({
            "origin": f"celebrity:{rel}",
            "path": base / rel,
            "title": Path(rel).stem,
            "description": f"{grid} 第 {row_no} 行第 {col_no} 列",
            "categories": [batch] if batch else [],
            "tags": [t for t in ("人物", "celebrity", grid) if t],
        })
    return lib, rows


def _library_data_root(root: Path) -> Path:
    return root / "canvas-studio" / ".library-data"


def src_upload(root: Path) -> tuple[dict[str, Any], list[Row]]:
    """Images previously uploaded into the legacy canvas library."""
    base = _library_data_root(root)
    lib = {"name": "上传素材", "facet": "general", "id": LIB_UPLOAD,
           "description": "从旧 canvas-studio 素材库迁入的用户上传图片。"}
    rows: list[Row] = []
    db = base / "library.sqlite3"
    if not db.exists():
        return lib, rows
    con = sqlite3.connect(str(db))
    con.row_factory = sqlite3.Row
    try:
        rows_db = con.execute(
            "SELECT * FROM assets WHERE kind = 'image' AND (deleted_at IS NULL OR deleted_at = '')"
        ).fetchall()
        links: dict[str, list[str]] = {}
        for lr in con.execute("SELECT library_id, asset_id FROM library_assets").fetchall():
            links.setdefault(lr["asset_id"], []).append(lr["library_id"])
        lib_names = {r["id"]: r["name"] for r in con.execute("SELECT id, name FROM libraries").fetchall()}
    finally:
        con.close()

    for r in rows_db:
        storage = str(r["storage"] or "upload")
        rel = str(r["path"] or "")
        if not rel:
            continue
        cats = [lib_names[l] for l in links.get(r["id"], []) if lib_names.get(l)]
        tags = [t for t in str(r["tags"] or "").split(",") if t.strip()]
        rows.append({
            "origin": f"library_data:{r['id']}",
            # legacy kept every binary under .library-data/images/<path>
            "path": base / "images" / rel,
            "title": str(r["title"] or Path(rel).stem),
            "description": str(r["text"] or ""),
            "categories": cats,
            "tags": ["上传"] + tags,
        })
    return lib, rows


def src_scenes(root: Path) -> tuple[dict[str, Any], list[Row]]:
    """230 Chinese scene prompts as reusable text assets."""
    base = root / "canvas-studio" / ".local-dev"
    data = json.loads((base / "scenes.json").read_text(encoding="utf-8"))
    lib = {"name": "场景提示词", "facet": "prompt", "id": LIB_SCENE,
           "description": "230 条中文场景描述，可直接作为背景氛围提示词复用。"}
    rows: list[Row] = []
    for it in data:
        sid = str(it.get("id") or "").strip()
        name = str(it.get("name") or "").strip()
        tags = [str(t).strip() for t in (it.get("tags") or []) if str(t).strip()]
        rows.append({
            "origin": f"scenes:{sid}",
            "path": base / "scenes.json",
            "title": name or sid,
            "description": str(it.get("description") or ""),
            "text_content": str(it.get("description") or ""),
            "categories": [tags[0]] if tags else [],
            "tags": tags,
        })
    return lib, rows


def src_stickers(root: Path) -> tuple[dict[str, Any], list[Row]]:
    """40 sticker-sheet prompts (props + journal strips)."""
    base = root / "canvas-studio" / ".local-dev"
    lib = {"name": "道具与贴纸提示词", "facet": "prompt", "id": LIB_STICKER,
           "description": "道具贴纸格与手账贴纸长条的完整生图提示词。"}
    rows: list[Row] = []
    specs = [
        ("prop-sticker-grid-batch.json", "道具贴纸格", "道具贴纸"),
        ("journal-sticker-strip-batch.json", "手账贴纸长条", "手账贴纸"),
    ]
    for fname, label, tag in specs:
        p = base / fname
        if not p.exists():
            continue
        d = json.loads(p.read_text(encoding="utf-8"))
        for i, job in enumerate(d.get("jobs") or [], start=1):
            prompt = str(job.get("prompt") or "").strip()
            if not prompt:
                continue
            rows.append({
                "origin": f"{p.stem}:{i}",
                "path": p,
                "title": f"{label} {i:02d}",
                "description": f"模型 {job.get('model') or '-'} · 尺寸 {job.get('size') or '-'}",
                "text_content": prompt,
                "categories": [label],
                "tags": [tag, str(job.get("model") or "")],
            })
    return lib, rows


SOURCES: dict[str, tuple[str, Callable[[Path], tuple[dict[str, Any], list[Row]]], str, str]] = {
    "costume": ("服装灵感", src_costume, "image", "garment"),
    "pose":    ("姿势参考", src_pose, "image", "pose"),
    "person":  ("人物参考", src_person, "image", "person"),
    "upload":  ("上传素材", src_upload, "image", "general"),
    "scenes":  ("场景提示词", src_scenes, "text", "prompt"),
    "stickers": ("道具与贴纸提示词", src_stickers, "text", "prompt"),
}


# ---------------------------------------------------------------- main

def main() -> int:
    ap = argparse.ArgumentParser(description="Import legacy assets into the unified library")
    ap.add_argument("--root", default=str(DEFAULT_ROOT), help="legacy project root")
    ap.add_argument("--only", default="", help="comma separated: " + ",".join(SOURCES))
    ap.add_argument("--limit", type=int, default=0, help="max items per source")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    root = Path(args.root)
    if not root.exists():
        print(f"legacy root not found: {root}")
        return 2

    wanted = [s.strip() for s in args.only.split(",") if s.strip()] or list(SOURCES)
    unknown = [w for w in wanted if w not in SOURCES]
    if unknown:
        print(f"unknown source(s): {', '.join(unknown)}")
        return 2

    seen = existing_origins()
    print(f"already imported origins: {len(seen)}")
    if args.dry_run:
        print("DRY RUN — nothing will be written")

    grand = Stats()
    for name in wanted:
        display, loader, kind, facet = SOURCES[name]
        print(f"\n== {name} · {display}")
        try:
            lib_meta, rows = loader(root)
        except FileNotFoundError as exc:
            print(f"  source missing: {exc}")
            grand.missing += 1
            continue
        except Exception as exc:
            print(f"  loader failed: {exc}")
            grand.failed += 1
            continue

        print(f"  candidate rows: {len(rows)}")
        if not rows:
            continue
        if args.dry_run:
            lib = {"id": lib_meta["id"], "name": lib_meta["name"]}
        else:
            lib = assets_svc.ensure_library(
                name=lib_meta["name"],
                facet=lib_meta.get("facet", facet),
                description=lib_meta.get("description", ""),
                sort=list(SOURCES).index(name),
                library_id=lib_meta["id"],
            )
            print(f"  library: {lib['name']} ({lib['id']})")

        limit = args.limit or None
        if kind == "image":
            st = import_images(lib, rows, facet=facet, seen=seen,
                               dry_run=args.dry_run, limit=limit, label=name)
        else:
            st = import_texts(lib, rows, facet=facet, seen=seen,
                              dry_run=args.dry_run, limit=limit)
        st.report(name)
        grand.imported += st.imported
        grand.skipped += st.skipped
        grand.missing += st.missing
        grand.failed += st.failed

    print("\n== summary")
    grand.report("all")
    if not args.dry_run:
        libs = assets_svc.list_libraries()
        total = sum(int(l.get("asset_count") or 0) for l in libs)
        print(f"  libraries={len(libs)} assets={total}")
        for l in libs:
            print(f"    - {l['name']:<14} {l.get('facet', ''):<9} {l.get('asset_count', 0):>5} 条")
    return 0 if grand.failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
