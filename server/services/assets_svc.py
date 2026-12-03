"""Unified Asset Library service (libraries, categories, tags, image/text assets)."""
from __future__ import annotations

import json
import uuid
from pathlib import Path
from typing import Any

from core import audit
from core.blobs import blob_urls, save_bytes, save_file
from core.db import connect, now_ts, transaction

IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".gif"}

FACET_META = [
    {"id": "garment", "label": "服装"},
    {"id": "pose", "label": "姿势"},
    {"id": "person", "label": "人物"},
    {"id": "scene", "label": "场景"},
    {"id": "prop", "label": "道具与贴纸"},
    {"id": "prompt", "label": "提示词"},
    {"id": "general", "label": "综合"},
]


def list_libraries() -> list[dict[str, Any]]:
    con = connect()
    try:
        rows = con.execute(
            """
            SELECT l.*,
                   (SELECT COUNT(*) FROM assets a WHERE a.library_id = l.id AND a.deleted_at IS NULL) AS asset_count
            FROM libraries l
            ORDER BY l.sort ASC, l.created_at ASC
            """
        ).fetchall()
        libs = [dict(r) for r in rows]
        for lib in libs:
            cats = con.execute(
                """
                SELECT c.id, c.name, c.parent_id, c.sort,
                       (SELECT COUNT(*) FROM asset_categories ac
                        JOIN assets a ON a.id = ac.asset_id
                        WHERE ac.category_id = c.id AND a.deleted_at IS NULL) AS count
                FROM categories c
                WHERE c.library_id = ?
                ORDER BY c.sort ASC, c.name ASC
                """,
                (lib["id"],),
            ).fetchall()
            lib["categories"] = [dict(c) for c in cats]
    finally:
        con.close()
    return libs


def ensure_library(
    *,
    name: str,
    facet: str = "general",
    description: str = "",
    icon: str = "folder",
    sort: int = 0,
    library_id: str | None = None,
) -> dict[str, Any]:
    con = connect()
    try:
        if library_id:
            row = con.execute("SELECT * FROM libraries WHERE id = ?", (library_id,)).fetchone()
            if row:
                return dict(row)
        row = con.execute("SELECT * FROM libraries WHERE name = ? AND facet = ?", (name.strip(), facet.strip())).fetchone()
        if row:
            return dict(row)
    finally:
        con.close()
    return create_library(name=name, facet=facet, description=description, icon=icon, sort=sort, library_id=library_id)


def create_library(
    *,
    name: str,
    facet: str = "general",
    description: str = "",
    icon: str = "folder",
    sort: int = 0,
    library_id: str | None = None,
) -> dict[str, Any]:
    lid = (library_id or "").strip() or f"lib_{uuid.uuid4().hex[:10]}"
    ts = now_ts()
    with transaction() as con:
        con.execute(
            """
            INSERT INTO libraries(id, name, description, facet, icon, sort, created_at, updated_at)
            VALUES(?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (lid, name.strip() or "新建素材库", description.strip(), facet.strip() or "general", icon, int(sort), ts, ts),
        )
    con = connect()
    try:
        row = con.execute("SELECT * FROM libraries WHERE id = ?", (lid,)).fetchone()
    finally:
        con.close()
    return dict(row)  # type: ignore[arg-type]


def update_library(library_id: str, patch: dict[str, Any]) -> dict[str, Any] | None:
    con = connect()
    try:
        cur = con.execute("SELECT * FROM libraries WHERE id = ?", (library_id,)).fetchone()
    finally:
        con.close()
    if not cur:
        return None
    name = (patch.get("name") if "name" in patch else cur["name"]).strip() or cur["name"]
    desc = (patch.get("description") if "description" in patch else cur["description"]).strip()
    facet = (patch.get("facet") if "facet" in patch else cur["facet"]).strip() or cur["facet"]
    icon = (patch.get("icon") if "icon" in patch else cur["icon"]).strip() or cur["icon"]
    sort = int(patch["sort"]) if "sort" in patch else int(cur["sort"])
    with transaction() as con:
        con.execute(
            "UPDATE libraries SET name=?, description=?, facet=?, icon=?, sort=?, updated_at=? WHERE id=?",
            (name, desc, facet, icon, sort, now_ts(), library_id),
        )
    con = connect()
    try:
        row = con.execute("SELECT * FROM libraries WHERE id = ?", (library_id,)).fetchone()
    finally:
        con.close()
    return dict(row) if row else None


def delete_library(library_id: str) -> bool:
    with transaction() as con:
        # Orphaned assets would otherwise linger: invisible in every library view
        # but still counted in storage stats and blob garbage collection.
        assets = con.execute(
            "UPDATE assets SET deleted_at = ?, updated_at = ? WHERE library_id = ? AND deleted_at IS NULL",
            (now_ts(), now_ts(), library_id),
        ).rowcount
        cur = con.execute("DELETE FROM libraries WHERE id = ?", (library_id,))
    if cur.rowcount:
        audit.log("library.delete", library_id=library_id, assets_soft_deleted=assets)
    return cur.rowcount > 0


# ---- Categories & Tags ----

def ensure_category(con: Any, library_id: str, name: str, sort: int = 0) -> str:
    clean = name.strip()
    row = con.execute(
        "SELECT id FROM categories WHERE library_id = ? AND name = ?",
        (library_id, clean),
    ).fetchone()
    if row:
        return str(row["id"])
    cid = f"cat_{uuid.uuid4().hex[:10]}"
    con.execute(
        "INSERT INTO categories(id, library_id, parent_id, name, sort, created_at) VALUES(?, ?, NULL, ?, ?, ?)",
        (cid, library_id, clean, sort, now_ts()),
    )
    return cid


def create_category(library_id: str, name: str, sort: int = 0) -> dict[str, Any]:
    with transaction() as con:
        cid = ensure_category(con, library_id, name, sort=sort)
    con = connect()
    try:
        row = con.execute("SELECT * FROM categories WHERE id = ?", (cid,)).fetchone()
    finally:
        con.close()
    return dict(row)  # type: ignore[arg-type]


def delete_category(category_id: str) -> bool:
    with transaction() as con:
        cur = con.execute("DELETE FROM categories WHERE id = ?", (category_id,))
    return cur.rowcount > 0


def ensure_tag(con: Any, name: str) -> str:
    clean = name.strip()
    row = con.execute("SELECT id FROM tags WHERE name = ?", (clean,)).fetchone()
    if row:
        return str(row["id"])
    tid = f"tag_{uuid.uuid4().hex[:10]}"
    con.execute("INSERT INTO tags(id, name, created_at) VALUES(?, ?, ?)", (tid, clean, now_ts()))
    return tid


def list_tags(limit: int = 120) -> list[dict[str, Any]]:
    con = connect()
    try:
        rows = con.execute(
            """
            SELECT t.id, t.name, COUNT(at.asset_id) AS count
            FROM tags t
            LEFT JOIN asset_tags at ON at.tag_id = t.id
            LEFT JOIN assets a ON a.id = at.asset_id AND a.deleted_at IS NULL
            GROUP BY t.id
            HAVING count > 0
            ORDER BY count DESC, t.name ASC
            LIMIT ?
            """,
            (max(1, min(500, int(limit))),),
        ).fetchall()
    finally:
        con.close()
    return [dict(r) for r in rows]


# ---- Assets ----

def _hydrate_assets(con: Any, rows: list[Any]) -> list[dict[str, Any]]:
    if not rows:
        return []
    ids = [r["id"] for r in rows]
    ph = ",".join("?" for _ in ids)

    cat_map: dict[str, list[dict[str, str]]] = {i: [] for i in ids}
    for cr in con.execute(
        f"""
        SELECT ac.asset_id, c.id, c.name
        FROM asset_categories ac
        JOIN categories c ON c.id = ac.category_id
        WHERE ac.asset_id IN ({ph})
        """,
        ids,
    ).fetchall():
        cat_map[cr["asset_id"]].append({"id": cr["id"], "name": cr["name"]})

    tag_map: dict[str, list[str]] = {i: [] for i in ids}
    for tr in con.execute(
        f"""
        SELECT at.asset_id, t.name
        FROM asset_tags at
        JOIN tags t ON t.id = at.tag_id
        WHERE at.asset_id IN ({ph})
        ORDER BY t.name ASC
        """,
        ids,
    ).fetchall():
        tag_map[tr["asset_id"]].append(tr["name"])

    lib_ids = list({r["library_id"] for r in rows})
    lph = ",".join("?" for _ in lib_ids)
    lib_names = {
        lr["id"]: lr["name"]
        for lr in con.execute(f"SELECT id, name FROM libraries WHERE id IN ({lph})", lib_ids).fetchall()
    }

    out: list[dict[str, Any]] = []
    for r in rows:
        d = dict(r)
        try:
            d["meta"] = json.loads(d.pop("meta_json", "{}") or "{}")
        except Exception:
            d["meta"] = {}
        d["library_name"] = lib_names.get(d["library_id"], "")
        d["categories"] = cat_map.get(d["id"], [])
        d["category_names"] = [c["name"] for c in d["categories"]]
        d["tags"] = tag_map.get(d["id"], [])
        sha = d.get("blob_sha")
        if sha:
            d.update(blob_urls(sha))
        else:
            d["url"] = ""
            d["thumb_url"] = ""
            d["preview_url"] = ""
        out.append(d)
    return out


def get_asset(asset_id: str) -> dict[str, Any] | None:
    con = connect()
    try:
        row = con.execute("SELECT * FROM assets WHERE id = ?", (asset_id,)).fetchone()
        if not row:
            return None
        return _hydrate_assets(con, [row])[0]
    finally:
        con.close()


def list_assets(
    *,
    library_id: str = "",
    facet: str = "",
    kind: str = "",
    category_id: str = "",
    category_name: str = "",
    tag: str = "",
    q: str = "",
    deleted: bool = False,
    limit: int = 60,
    offset: int = 0,
) -> dict[str, Any]:
    where: list[str] = ["a.deleted_at IS NOT NULL" if deleted else "a.deleted_at IS NULL"]
    params: list[Any] = []
    joins: list[str] = []

    if library_id:
        where.append("a.library_id = ?")
        params.append(library_id)
    if facet:
        where.append("a.facet = ?")
        params.append(facet)
    if kind:
        where.append("a.kind = ?")
        params.append(kind)
    if category_id:
        joins.append("JOIN asset_categories acf ON acf.asset_id = a.id")
        where.append("acf.category_id = ?")
        params.append(category_id)
    elif category_name:
        joins.append("JOIN asset_categories acf ON acf.asset_id = a.id JOIN categories cf ON cf.id = acf.category_id")
        where.append("cf.name = ?")
        params.append(category_name)
    if tag:
        joins.append("JOIN asset_tags atf ON atf.asset_id = a.id JOIN tags tf ON tf.id = atf.tag_id")
        where.append("tf.name = ?")
        params.append(tag)
    if q.strip():
        like = f"%{q.strip()}%"
        where.append(
            """(a.title LIKE ? OR a.description LIKE ? OR a.text_content LIKE ?
                OR EXISTS (SELECT 1 FROM asset_tags atq JOIN tags tq ON tq.id = atq.tag_id WHERE atq.asset_id = a.id AND tq.name LIKE ?)
                OR EXISTS (SELECT 1 FROM asset_categories acq JOIN categories cq ON cq.id = acq.category_id WHERE acq.asset_id = a.id AND cq.name LIKE ?))"""
        )
        params.extend([like, like, like, like, like])

    jsql = " " + " ".join(joins) if joins else ""
    wsql = " WHERE " + " AND ".join(where)
    limit = max(1, min(200, int(limit or 60)))
    offset = max(0, int(offset or 0))

    con = connect()
    try:
        total = con.execute(f"SELECT COUNT(DISTINCT a.id) FROM assets a{jsql}{wsql}", params).fetchone()[0]
        rows = con.execute(
            f"SELECT DISTINCT a.* FROM assets a{jsql}{wsql} ORDER BY a.created_at DESC LIMIT ? OFFSET ?",
            [*params, limit, offset],
        ).fetchall()
        items = _hydrate_assets(con, rows)
    finally:
        con.close()
    return {"total": total, "limit": limit, "offset": offset, "items": items}


def create_asset(
    *,
    library_id: str,
    title: str,
    kind: str = "image",
    facet: str | None = None,
    description: str = "",
    text_content: str = "",
    blob_info: dict[str, Any] | None = None,
    categories: list[str] | None = None,
    tags: list[str] | None = None,
    meta: dict[str, Any] | None = None,
    asset_id: str | None = None,
) -> dict[str, Any]:
    con = connect()
    try:
        lib = con.execute("SELECT * FROM libraries WHERE id = ?", (library_id,)).fetchone()
    finally:
        con.close()
    if not lib:
        raise KeyError("素材库不存在")

    aid = (asset_id or "").strip() or f"ast_{uuid.uuid4().hex[:12]}"
    use_facet = (facet or lib["facet"] or "general").strip()
    ts = now_ts()
    sha = blob_info["sha256"] if blob_info else None
    mime = blob_info["mime"] if blob_info else ("text/plain" if kind == "text" else "")
    w = int(blob_info.get("width", 0)) if blob_info else 0
    h = int(blob_info.get("height", 0)) if blob_info else 0

    with transaction() as con:
        con.execute(
            """
            INSERT INTO assets(
                id, library_id, kind, facet, title, description, text_content,
                blob_sha, mime, width, height, meta_json, deleted_at, created_at, updated_at
            ) VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL, ?, ?)
            """,
            (
                aid, library_id, kind, use_facet, title.strip() or "未命名素材",
                description.strip(), text_content,
                sha, mime, w, h, json.dumps(meta or {}, ensure_ascii=False), ts, ts,
            ),
        )
        for cname in (categories or []):
            if cname and cname.strip():
                cid = ensure_category(con, library_id, cname.strip())
                con.execute("INSERT OR IGNORE INTO asset_categories(asset_id, category_id) VALUES(?, ?)", (aid, cid))
        for tname in (tags or []):
            if tname and tname.strip():
                tid = ensure_tag(con, tname.strip())
                con.execute("INSERT OR IGNORE INTO asset_tags(asset_id, tag_id) VALUES(?, ?)", (aid, tid))
    return get_asset(aid)  # type: ignore[return-value]


def update_asset(asset_id: str, patch: dict[str, Any]) -> dict[str, Any] | None:
    cur = get_asset(asset_id)
    if not cur:
        return None
    lib_id = (patch.get("library_id") or cur["library_id"]).strip()
    title = (patch["title"].strip() if isinstance(patch.get("title"), str) else cur["title"]) or cur["title"]
    desc = patch["description"].strip() if isinstance(patch.get("description"), str) else cur["description"]
    text_content = patch["text_content"] if isinstance(patch.get("text_content"), str) else cur["text_content"]
    facet = (patch["facet"].strip() if isinstance(patch.get("facet"), str) else cur["facet"]) or cur["facet"]

    with transaction() as con:
        con.execute(
            """
            UPDATE assets SET library_id=?, title=?, description=?, text_content=?, facet=?, updated_at=?
            WHERE id=?
            """,
            (lib_id, title, desc, text_content, facet, now_ts(), asset_id),
        )
        if "categories" in patch and isinstance(patch["categories"], list):
            con.execute("DELETE FROM asset_categories WHERE asset_id = ?", (asset_id,))
            for cname in patch["categories"]:
                if cname and str(cname).strip():
                    cid = ensure_category(con, lib_id, str(cname).strip())
                    con.execute("INSERT OR IGNORE INTO asset_categories(asset_id, category_id) VALUES(?, ?)", (asset_id, cid))
        if "tags" in patch and isinstance(patch["tags"], list):
            con.execute("DELETE FROM asset_tags WHERE asset_id = ?", (asset_id,))
            for tname in patch["tags"]:
                if tname and str(tname).strip():
                    tid = ensure_tag(con, str(tname).strip())
                    con.execute("INSERT OR IGNORE INTO asset_tags(asset_id, tag_id) VALUES(?, ?)", (asset_id, tid))
    return get_asset(asset_id)


def soft_delete_assets(asset_ids: list[str]) -> int:
    if not asset_ids:
        return 0
    ph = ",".join("?" for _ in asset_ids)
    with transaction() as con:
        cur = con.execute(f"UPDATE assets SET deleted_at = ? WHERE id IN ({ph}) AND deleted_at IS NULL", [now_ts(), *asset_ids])
    audit.log("assets.soft_delete", count=cur.rowcount, requested=len(asset_ids),
              sample=[str(i) for i in asset_ids[:5]])
    return cur.rowcount


def restore_assets(asset_ids: list[str]) -> int:
    if not asset_ids:
        return 0
    ph = ",".join("?" for _ in asset_ids)
    with transaction() as con:
        cur = con.execute(f"UPDATE assets SET deleted_at = NULL, updated_at = ? WHERE id IN ({ph})", [now_ts(), *asset_ids])
    return cur.rowcount


def purge_assets(asset_ids: list[str]) -> int:
    if not asset_ids:
        return 0
    ph = ",".join("?" for _ in asset_ids)
    with transaction() as con:
        cur = con.execute(f"DELETE FROM assets WHERE id IN ({ph})", asset_ids)
    audit.log("assets.purge", count=cur.rowcount, requested=len(asset_ids),
              sample=[str(i) for i in asset_ids[:5]])
    return cur.rowcount


def import_local_folder(
    *,
    folder_path: str,
    library_id: str,
    category_from_subfolder: bool = True,
    extra_tags: list[str] | None = None,
    max_files: int = 2000,
) -> dict[str, Any]:
    """Generic local folder importer (zero hardcoded external paths)."""
    root = Path(folder_path).expanduser().resolve()
    if not root.exists() or not root.is_dir():
        raise ValueError(f"目录不存在：{folder_path}")

    con = connect()
    try:
        lib = con.execute("SELECT * FROM libraries WHERE id = ?", (library_id,)).fetchone()
        if not lib:
            raise KeyError("目标素材库不存在")
        existing_shas = {
            r["blob_sha"]
            for r in con.execute("SELECT blob_sha FROM assets WHERE library_id = ? AND blob_sha IS NOT NULL", (library_id,)).fetchall()
        }
    finally:
        con.close()

    imported = 0
    skipped = 0
    files = [p for p in sorted(root.rglob("*")) if p.is_file() and p.suffix.lower() in IMAGE_EXTS]
    for f in files[:max_files]:
        blob = save_file(f)
        if blob["sha256"] in existing_shas:
            skipped += 1
            continue
        existing_shas.add(blob["sha256"])
        cats: list[str] = []
        if category_from_subfolder and f.parent != root:
            cats.append(f.parent.name)
        create_asset(
            library_id=library_id,
            title=f.stem,
            kind="image",
            facet=lib["facet"],
            blob_info=blob,
            categories=cats,
            tags=list(extra_tags or []),
            meta={"source_file": f.name},
        )
        imported += 1
    return {"imported": imported, "skipped": skipped, "scanned": min(len(files), max_files)}
