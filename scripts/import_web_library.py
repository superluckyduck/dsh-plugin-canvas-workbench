"""Import the *web-version* canvas-studio asset library into the unified store.

The web deployment keeps a much richer library than the Windows checkout: 5408
image assets across costumes / poses / prop stickers / journal stickers /
person stickers / scenes.  This script consumes a manifest produced on the
remote host (``asset_id, library, facet, title, tags, origin, mime, rel,
sha256, size``) plus the already-downloaded files, and imports only what the
local store does not have yet.

Dedup rules
-----------
* content level: a remote row is skipped when its ``sha256`` is already
  referenced by any local asset (or already present as a blob);
* row level: ``meta_json.web_asset_id`` makes re-runs idempotent.

Usage
-----
    python scripts/import_web_library.py --manifest .tmp/web-manifest.tsv \
        --files .tmp/incoming/files --dry-run
    python scripts/import_web_library.py --manifest .tmp/web-manifest.tsv \
        --files .tmp/incoming/files
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "server"))

from core.blobs import ensure_thumb, save_file  # noqa: E402
from core.db import connect  # noqa: E402
from services import assets_svc  # noqa: E402

# remote library name -> (library id, library name, facet, description, category rule)
# 用户判定为「不正常素材」的批次，默认永不导入（重跑脚本也不会复活）。
# pose:pair60_* 为成对生成批次；pose:upper80v2_* 含明显性化动作，均已从本地库清理。
DENY_ORIGIN_PREFIXES: tuple[str, ...] = ("pose:pair60_", "pose:upper80v2_")


LIBSPEC: dict[str, tuple[str, str, str, str, str]] = {
    "姿势素材库": (
        "lib_pose_multi", "姿势参考·多角度", "pose",
        "LUPI 生成的姿势库：每个姿势含正面 / 侧面 / 斜侧 / 俯视 / 仰视五个角度。",
        "pose_system",
    ),
    "服装素材库": (
        "lib_costume_web", "服装参考·网页版", "garment",
        "网页版服装参考库，按季节与风格归类。",
        "first_tag",
    ),
    "道具贴纸库-20261119": (
        "lib_prop_sticker", "道具贴纸", "prop",
        "透明背景道具贴纸，5×5 宫格切分，可按物件检索。",
        "last_tag",
    ),
    "手账贴纸库-20261120": (
        "lib_journal_strip", "手账贴纸长条", "prop",
        "手账风密集贴纸长条，透明背景，可整条使用。",
        "last_tag",
    ),
    "手账贴纸精确分割库-20261120": (
        "lib_journal_cut", "手账贴纸·精确分割", "prop",
        "从手账长条按透明边界精确切分的独立贴纸。",
        "last_tag",
    ),
    "人物贴纸库-20261120": (
        "lib_person_sticker", "人物贴纸", "person",
        "写实感人像贴纸，5×5 宫格切分，透明背景。",
        "last_tag",
    ),
    "写实中国人贴纸库-20261120": (
        "lib_person_cn", "写实中国人贴纸", "person",
        "写实中国人像贴纸，5×5 宫格等分切片，透明背景。",
        "last_tag",
    ),
    "场景素材-20261118": (
        "lib_scene_img", "场景图", "scene",
        "九宫格切分后的独立场景图，与「场景提示词」库一一对应。",
        "scene",
    ),
    "场景九宫格原图-20261118": (
        "lib_grid_source", "宫格原图", "general",
        "尚未切分的九宫格原图与批次结果，留作再切分来源。",
        "grid",
    ),
}

NO_LIBRARY = ("lib_grid_source", "宫格原图", "general", "尚未切分的九宫格原图与批次结果，留作再切分来源。", "grid")


def split_tags(raw: str) -> list[str]:
    return [t for t in (raw or "").replace(",", " ").split() if t]


def pick_spec(lib_names: str) -> tuple[str, str, str, str, str]:
    for name in (lib_names or "").split("|"):
        name = name.strip()
        if name in LIBSPEC:
            return LIBSPEC[name]
    return NO_LIBRARY


def category_of(rule: str, tags: list[str], title: str, origin: str) -> tuple[str, list[str]]:
    """Return (category, remaining tags) for a remote row."""
    if rule == "pose_system":
        # "全身单人・性感系 站姿 正面 P001"
        system = tags[0] if tags else "未分类"
        rest = tags[1:]
        return system, rest
    if rule == "first_tag":
        if not tags:
            return "", []
        return tags[0], tags[1:]
    if rule == "last_tag":
        if not tags:
            return "", []
        return tags[-1], tags[:-1]
    if rule == "scene":
        return "场景图", tags
    if rule == "grid":
        return "宫格原图", []
    return "", tags


def clean_title(title: str, origin: str, index: int) -> str:
    t = (title or "").strip()
    generic = {"", "LUPI 生成结果.png", "LUPI 生成结果", "未命名素材"}
    if t in generic:
        stem = (origin or "").split(":")[-1] or f"{index:04d}"
        return f"宫格原图 · {stem}"
    return t


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--manifest", required=True)
    ap.add_argument("--files", required=True, help="目录：里面是 <sha>.<ext> 文件")
    ap.add_argument("--only", default="", help="只导某个远程库名（逗号分隔）")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument(
        "--allow-denied",
        action="store_true",
        help="连 DENY_ORIGIN_PREFIXES 里的批次也导入（默认跳过，避免把已清掉的异常素材重新拉回）",
    )
    args = ap.parse_args()

    manifest = Path(args.manifest)
    files_dir = Path(args.files)
    only = {x.strip() for x in args.only.split(",") if x.strip()}

    with manifest.open(encoding="utf-8") as f:
        rows = list(csv.DictReader(f, delimiter="\t"))
    if only:
        rows = [r for r in rows if (r.get("library_names") or "") in only]
    if args.limit:
        rows = rows[: args.limit]

    con = connect()
    try:
        existing_sha = {r["blob_sha"] for r in con.execute("SELECT blob_sha FROM assets WHERE blob_sha IS NOT NULL")}
        existing_blobs = {r["sha256"] for r in con.execute("SELECT sha256 FROM blobs")}
        done_ids = set()
        for r in con.execute("SELECT meta_json FROM assets WHERE meta_json LIKE '%web_asset_id%'"):
            try:
                meta = json.loads(r["meta_json"] or "{}")
            except Exception:
                continue
            wid = meta.get("web_asset_id")
            if wid:
                done_ids.add(wid)
    finally:
        con.close()

    print(f"manifest rows: {len(rows)}  已有素材 sha: {len(existing_sha)}  blob: {len(existing_blobs)}  已导入行: {len(done_ids)}")

    stats = {
        "created": 0,
        "skipped_dup": 0,
        "skipped_done": 0,
        "skipped_missing": 0,
        "skipped_denied": 0,
        "failed": 0,
    }
    by_lib: dict[str, int] = {}
    t0 = time.time()
    libs_ready: set[str] = set()

    for i, row in enumerate(rows, 1):
        origin = row.get("origin") or ""
        if not args.allow_denied and any(origin.startswith(p) for p in DENY_ORIGIN_PREFIXES):
            stats["skipped_denied"] += 1
            continue
        wid = row.get("asset_id") or ""
        if wid in done_ids:
            stats["skipped_done"] += 1
            continue
        sha = row.get("sha256") or ""
        if not sha:
            stats["skipped_missing"] += 1
            continue
        if sha in existing_sha or sha in existing_blobs:
            stats["skipped_dup"] += 1
            continue
        src = None
        for ext in (".png", ".webp", ".jpg", ".jpeg"):
            cand = files_dir / f"{sha}{ext}"
            if cand.exists():
                src = cand
                break
        if src is None:
            stats["skipped_missing"] += 1
            continue

        spec = pick_spec(row.get("library_names") or "")
        lib_id, lib_name, lib_facet, lib_desc, rule = spec
        if args.dry_run:
            stats["created"] += 1
            by_lib[lib_name] = by_lib.get(lib_name, 0) + 1
            if stats["created"] % 200 == 0:
                print(f"  [dry] {stats['created']} rows ...", flush=True)
            continue

        try:
            if lib_id not in libs_ready:
                assets_svc.ensure_library(
                    name=lib_name, facet=lib_facet, description=lib_desc, sort=0, library_id=lib_id,
                )
                libs_ready.add(lib_id)
            blob = save_file(src)
            ensure_thumb(blob["sha256"], "card")
            tags = split_tags(row.get("tags") or "")
            category, keep_tags = category_of(rule, tags, row.get("title") or "", row.get("origin") or "")
            assets_svc.create_asset(
                library_id=lib_id,
                title=clean_title(row.get("title") or "", row.get("origin") or "", i),
                kind="image",
                facet=row.get("facet") or lib_facet,
                description=(f"来源：网页版素材库 · {lib_name}"),
                blob_info=blob,
                categories=[category] if category else [],
                tags=keep_tags,
                meta={"web_asset_id": wid, "web_origin": row.get("origin") or "", "web_library": row.get("library_names") or ""},
            )
            existing_sha.add(sha)
            existing_blobs.add(sha)
            stats["created"] += 1
            by_lib[lib_name] = by_lib.get(lib_name, 0) + 1
        except Exception as exc:  # noqa: BLE001
            stats["failed"] += 1
            print(f"  ! {wid} {exc}", flush=True)
            continue

        if stats["created"] % 100 == 0:
            rate = stats["created"] / max(time.time() - t0, 0.1)
            print(f"  {stats['created']} imported ({rate:.1f}/s) last={lib_name}", flush=True)

    print("\n== result ==")
    print(json.dumps({**stats, "by_library": by_lib, "elapsed_s": round(time.time() - t0, 1)}, ensure_ascii=False, indent=2))
    return 0 if stats["failed"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
