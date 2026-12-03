"""Unified generation history service shared by Canvas, Panel, Editor, Gallery, and /v1."""
from __future__ import annotations

import json
import uuid
from typing import Any

from core.blobs import blob_urls
from core.db import connect, now_ts, transaction


def _row_to_dict(row: Any) -> dict[str, Any]:
    d = dict(row)
    try:
        d["input_blobs"] = json.loads(d.pop("input_blobs_json", "[]") or "[]")
    except Exception:
        d["input_blobs"] = []
    try:
        d["meta"] = json.loads(d.pop("meta_json", "{}") or "{}")
    except Exception:
        d["meta"] = {}
    d["favorite"] = bool(d.get("favorite"))
    sha = d.get("output_blob_sha")
    if sha:
        d.update(blob_urls(sha))
    else:
        d["url"] = ""
        d["thumb_url"] = ""
        d["preview_url"] = ""
    return d


def record_history(
    *,
    source_page: str = "canvas",
    batch_id: str = "",
    upstream_id: str = "",
    upstream_name: str = "",
    model: str = "",
    mode: str = "generate",
    prompt: str = "",
    negative_prompt: str = "",
    size: str = "",
    ratio: str = "",
    input_blobs: list[str] | None = None,
    output_blob_sha: str | None = None,
    width: int = 0,
    height: int = 0,
    status: str = "done",
    error: str = "",
    elapsed_ms: int = 0,
    meta: dict[str, Any] | None = None,
) -> dict[str, Any]:
    hid = f"h_{uuid.uuid4().hex[:14]}"
    ts = now_ts()
    with transaction() as con:
        con.execute(
            """
            INSERT INTO history(
                id, source_page, batch_id, upstream_id, upstream_name,
                model, mode, prompt, negative_prompt, size, ratio,
                input_blobs_json, output_blob_sha, width, height,
                status, error, elapsed_ms, meta_json, favorite, created_at
            ) VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?)
            """,
            (
                hid, source_page, batch_id, upstream_id, upstream_name,
                model, mode, prompt, negative_prompt, size, ratio,
                json.dumps(input_blobs or [], ensure_ascii=False),
                output_blob_sha, width, height,
                status, error, elapsed_ms,
                json.dumps(meta or {}, ensure_ascii=False),
                ts,
            ),
        )
    return get_history_item(hid)  # type: ignore[return-value]


def get_history_item(history_id: str) -> dict[str, Any] | None:
    con = connect()
    try:
        row = con.execute("SELECT * FROM history WHERE id = ?", (history_id,)).fetchone()
    finally:
        con.close()
    return _row_to_dict(row) if row else None


def list_history(
    *,
    source_page: str = "",
    upstream_id: str = "",
    model: str = "",
    favorite: bool | None = None,
    q: str = "",
    limit: int = 60,
    offset: int = 0,
    include_deleted: bool = False,
) -> dict[str, Any]:
    where: list[str] = []
    params: list[Any] = []
    if not include_deleted:
        where.append("deleted_at IS NULL")
    if source_page:
        where.append("source_page = ?")
        params.append(source_page)
    if upstream_id:
        where.append("upstream_id = ?")
        params.append(upstream_id)
    if model:
        where.append("model = ?")
        params.append(model)
    if favorite is True:
        where.append("favorite = 1")
    if q.strip():
        like = f"%{q.strip()}%"
        where.append("(prompt LIKE ? OR model LIKE ? OR upstream_name LIKE ?)")
        params.extend([like, like, like])

    wsql = (" WHERE " + " AND ".join(where)) if where else ""
    limit = max(1, min(200, int(limit or 60)))
    offset = max(0, int(offset or 0))

    con = connect()
    try:
        total = con.execute(f"SELECT COUNT(*) FROM history{wsql}", params).fetchone()[0]
        rows = con.execute(
            f"SELECT * FROM history{wsql} ORDER BY created_at DESC LIMIT ? OFFSET ?",
            [*params, limit, offset],
        ).fetchall()
    finally:
        con.close()
    return {"total": total, "limit": limit, "offset": offset, "items": [_row_to_dict(r) for r in rows]}


def toggle_favorite(history_id: str, favorite: bool | None = None) -> dict[str, Any] | None:
    cur = get_history_item(history_id)
    if not cur:
        return None
    nxt = (not cur["favorite"]) if favorite is None else bool(favorite)
    with transaction() as con:
        con.execute("UPDATE history SET favorite = ? WHERE id = ?", (1 if nxt else 0, history_id))
    return get_history_item(history_id)


def delete_history(history_id: str, hard: bool = False) -> bool:
    with transaction() as con:
        if hard:
            cur = con.execute("DELETE FROM history WHERE id = ?", (history_id,))
        else:
            cur = con.execute("UPDATE history SET deleted_at = ? WHERE id = ?", (now_ts(), history_id))
    return cur.rowcount > 0
