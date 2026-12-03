"""Canvas boards and Panel drafts persistence in unified SQLite."""
from __future__ import annotations

import json
import uuid
from typing import Any

from core.blobs import blob_urls
from core.db import connect, now_ts, transaction


def _board_row(row: Any, include_content: bool = False) -> dict[str, Any]:
    d = dict(row)
    raw = d.pop("content_json", "{}")
    if include_content:
        try:
            d["content"] = json.loads(raw or "{}")
        except Exception:
            d["content"] = {}
    sha = d.get("thumb_blob_sha")
    if sha:
        d["thumb_url"] = blob_urls(sha)["thumb_url"]
    else:
        d["thumb_url"] = ""
    return d


def list_boards() -> list[dict[str, Any]]:
    con = connect()
    try:
        rows = con.execute("SELECT * FROM boards ORDER BY updated_at DESC").fetchall()
    finally:
        con.close()
    return [_board_row(r, include_content=False) for r in rows]


def get_board(board_id: str) -> dict[str, Any] | None:
    con = connect()
    try:
        row = con.execute("SELECT * FROM boards WHERE id = ?", (board_id,)).fetchone()
    finally:
        con.close()
    return _board_row(row, include_content=True) if row else None


def save_board(
    *,
    board_id: str | None = None,
    title: str = "未命名画布",
    content: dict[str, Any] | None = None,
    thumb_blob_sha: str | None = None,
) -> dict[str, Any]:
    bid = (board_id or "").strip() or f"bd_{uuid.uuid4().hex[:12]}"
    payload = content if isinstance(content, dict) else {}
    nodes = payload.get("nodes") if isinstance(payload.get("nodes"), list) else []
    node_count = len(nodes)
    ts = now_ts()
    with transaction() as con:
        existing = con.execute("SELECT revision FROM boards WHERE id = ?", (bid,)).fetchone()
        if existing:
            rev = int(existing["revision"]) + 1
            con.execute(
                """
                UPDATE boards SET title = ?, content_json = ?, thumb_blob_sha = COALESCE(?, thumb_blob_sha),
                    node_count = ?, revision = ?, updated_at = ?
                WHERE id = ?
                """,
                (title.strip() or "未命名画布", json.dumps(payload, ensure_ascii=False), thumb_blob_sha, node_count, rev, ts, bid),
            )
        else:
            con.execute(
                """
                INSERT INTO boards(id, title, content_json, thumb_blob_sha, node_count, revision, created_at, updated_at)
                VALUES(?, ?, ?, ?, ?, 1, ?, ?)
                """,
                (bid, title.strip() or "未命名画布", json.dumps(payload, ensure_ascii=False), thumb_blob_sha, node_count, ts, ts),
            )
    return get_board(bid)  # type: ignore[return-value]


def delete_board(board_id: str) -> bool:
    with transaction() as con:
        cur = con.execute("DELETE FROM boards WHERE id = ?", (board_id,))
    return cur.rowcount > 0


# ---- Panel drafts ----

def list_drafts() -> list[dict[str, Any]]:
    con = connect()
    try:
        rows = con.execute("SELECT id, title, created_at, updated_at FROM panel_drafts ORDER BY updated_at DESC").fetchall()
    finally:
        con.close()
    return [dict(r) for r in rows]


def get_draft(draft_id: str) -> dict[str, Any] | None:
    con = connect()
    try:
        row = con.execute("SELECT * FROM panel_drafts WHERE id = ?", (draft_id,)).fetchone()
    finally:
        con.close()
    if not row:
        return None
    d = dict(row)
    try:
        d["payload"] = json.loads(d.pop("payload_json", "{}") or "{}")
    except Exception:
        d["payload"] = {}
    return d


def save_draft(draft_id: str | None, title: str, payload: dict[str, Any]) -> dict[str, Any]:
    did = (draft_id or "").strip() or f"dr_{uuid.uuid4().hex[:10]}"
    ts = now_ts()
    with transaction() as con:
        con.execute(
            """
            INSERT INTO panel_drafts(id, title, payload_json, created_at, updated_at)
            VALUES(?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET title = excluded.title, payload_json = excluded.payload_json, updated_at = excluded.updated_at
            """,
            (did, title.strip() or "未命名草稿", json.dumps(payload or {}, ensure_ascii=False), ts, ts),
        )
    return get_draft(did)  # type: ignore[return-value]


def delete_draft(draft_id: str) -> bool:
    with transaction() as con:
        cur = con.execute("DELETE FROM panel_drafts WHERE id = ?", (draft_id,))
    return cur.rowcount > 0
