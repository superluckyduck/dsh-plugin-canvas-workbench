"""Multi-upstream CRUD, model syncing, and connection testing."""
from __future__ import annotations

import json
import time
import uuid
from typing import Any

from core.db import connect, now_ts, transaction
from providers.base import normalize_api_root
from providers.registry import get_adapter


def mask_key(raw: str) -> str:
    s = (raw or "").strip()
    if not s:
        return ""
    if len(s) <= 8:
        return "*" * len(s)
    return s[:4] + "…" + s[-4:]


def _row_to_dict(row: Any, include_secret: bool = False) -> dict[str, Any]:
    d = dict(row)
    try:
        config = json.loads(d.pop("config_json", "{}") or "{}")
    except Exception:
        config = {}
    try:
        models = json.loads(d.pop("models_json", "[]") or "[]")
    except Exception:
        models = []
    raw_key = d.pop("api_key", "") or ""
    d["config"] = config
    d["models"] = models
    d["is_default"] = bool(d.get("is_default"))
    d["enabled"] = bool(d.get("enabled"))
    d["api_key_set"] = bool(raw_key)
    d["api_key_masked"] = mask_key(raw_key)
    if include_secret:
        d["api_key"] = raw_key
    return d


def list_upstreams(include_secret: bool = False, enabled_only: bool = False) -> list[dict[str, Any]]:
    con = connect()
    try:
        sql = "SELECT * FROM upstreams"
        if enabled_only:
            sql += " WHERE enabled = 1"
        sql += " ORDER BY is_default DESC, created_at ASC"
        rows = con.execute(sql).fetchall()
    finally:
        con.close()
    return [_row_to_dict(r, include_secret=include_secret) for r in rows]


def get_upstream(upstream_id: str, include_secret: bool = False) -> dict[str, Any] | None:
    con = connect()
    try:
        row = con.execute("SELECT * FROM upstreams WHERE id = ?", (upstream_id,)).fetchone()
    finally:
        con.close()
    return _row_to_dict(row, include_secret=include_secret) if row else None


def resolve_upstream(upstream_id: str | None = None, include_secret: bool = True) -> dict[str, Any] | None:
    if upstream_id:
        u = get_upstream(upstream_id, include_secret=include_secret)
        if u:
            return u
    con = connect()
    try:
        row = con.execute(
            "SELECT * FROM upstreams WHERE enabled = 1 ORDER BY is_default DESC, created_at ASC LIMIT 1"
        ).fetchone()
    finally:
        con.close()
    return _row_to_dict(row, include_secret=include_secret) if row else None


def create_upstream(payload: dict[str, Any]) -> dict[str, Any]:
    uid = (payload.get("id") or "").strip() or f"up_{uuid.uuid4().hex[:10]}"
    name = (payload.get("name") or "").strip() or "未命名上游"
    adapter_type = (payload.get("adapter_type") or "openai").strip().lower()
    base_url = normalize_api_root(payload.get("base_url") or "")
    api_key = (payload.get("api_key") or "").strip()
    default_image_model = (payload.get("default_image_model") or "").strip()
    default_text_model = (payload.get("default_text_model") or "").strip()
    config = payload.get("config") if isinstance(payload.get("config"), dict) else {}
    models = payload.get("models") if isinstance(payload.get("models"), list) else []
    enabled = 1 if payload.get("enabled", True) else 0
    ts = now_ts()

    with transaction() as con:
        existing_count = con.execute("SELECT COUNT(*) FROM upstreams").fetchone()[0]
        is_default = 1 if (payload.get("is_default") or existing_count == 0) else 0
        if is_default:
            con.execute("UPDATE upstreams SET is_default = 0")
        con.execute(
            """
            INSERT INTO upstreams(
                id, name, adapter_type, base_url, api_key,
                default_image_model, default_text_model,
                config_json, models_json, models_synced_at,
                is_default, enabled, created_at, updated_at
            ) VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                uid, name, adapter_type, base_url, api_key,
                default_image_model, default_text_model,
                json.dumps(config, ensure_ascii=False),
                json.dumps(models, ensure_ascii=False),
                0.0,
                is_default, enabled, ts, ts,
            ),
        )
    return get_upstream(uid, include_secret=False)  # type: ignore[return-value]


def update_upstream(upstream_id: str, payload: dict[str, Any]) -> dict[str, Any] | None:
    cur = get_upstream(upstream_id, include_secret=True)
    if not cur:
        return None
    name = (payload.get("name") if "name" in payload else cur["name"]).strip() or cur["name"]
    adapter_type = (payload.get("adapter_type") if "adapter_type" in payload else cur["adapter_type"]).strip().lower()
    base_url = normalize_api_root(payload.get("base_url") if "base_url" in payload else cur["base_url"])
    # Only overwrite api_key when non-empty or explicit clear_api_key=True
    if payload.get("clear_api_key"):
        api_key = ""
    elif "api_key" in payload and str(payload.get("api_key") or "").strip():
        api_key = str(payload["api_key"]).strip()
    else:
        api_key = cur["api_key"]

    default_image_model = (
        payload.get("default_image_model") if "default_image_model" in payload else cur["default_image_model"]
    ).strip()
    default_text_model = (
        payload.get("default_text_model") if "default_text_model" in payload else cur["default_text_model"]
    ).strip()
    config = payload["config"] if isinstance(payload.get("config"), dict) else cur["config"]
    enabled = 1 if (payload.get("enabled") if "enabled" in payload else cur["enabled"]) else 0
    is_default = 1 if (payload.get("is_default") if "is_default" in payload else cur["is_default"]) else 0
    ts = now_ts()

    with transaction() as con:
        if is_default:
            con.execute("UPDATE upstreams SET is_default = 0 WHERE id != ?", (upstream_id,))
        con.execute(
            """
            UPDATE upstreams SET
                name = ?, adapter_type = ?, base_url = ?, api_key = ?,
                default_image_model = ?, default_text_model = ?,
                config_json = ?, is_default = ?, enabled = ?, updated_at = ?
            WHERE id = ?
            """,
            (
                name, adapter_type, base_url, api_key,
                default_image_model, default_text_model,
                json.dumps(config, ensure_ascii=False),
                is_default, enabled, ts, upstream_id,
            ),
        )
    return get_upstream(upstream_id, include_secret=False)


def set_default_upstream(upstream_id: str) -> dict[str, Any] | None:
    if not get_upstream(upstream_id):
        return None
    ts = now_ts()
    with transaction() as con:
        con.execute("UPDATE upstreams SET is_default = 0")
        con.execute("UPDATE upstreams SET is_default = 1, enabled = 1, updated_at = ? WHERE id = ?", (ts, upstream_id))
    return get_upstream(upstream_id, include_secret=False)


def delete_upstream(upstream_id: str) -> bool:
    with transaction() as con:
        cur = con.execute("DELETE FROM upstreams WHERE id = ?", (upstream_id,))
        if cur.rowcount == 0:
            return False
        # Ensure at least one default remains if any upstreams exist
        has_def = con.execute("SELECT 1 FROM upstreams WHERE is_default = 1 LIMIT 1").fetchone()
        if not has_def:
            first = con.execute("SELECT id FROM upstreams ORDER BY created_at ASC LIMIT 1").fetchone()
            if first:
                con.execute("UPDATE upstreams SET is_default = 1 WHERE id = ?", (first["id"],))
    return True


def sync_upstream_models(upstream_id: str) -> dict[str, Any]:
    up = get_upstream(upstream_id, include_secret=True)
    if not up:
        raise KeyError("上游不存在")
    adapter = get_adapter(up)
    models = adapter.list_models()
    ts = now_ts()
    def_img = up["default_image_model"]
    def_txt = up["default_text_model"]
    if not def_img:
        img_m = next((m["id"] for m in models if m.get("kind") == "image"), "")
        if img_m:
            def_img = img_m
    if not def_txt:
        txt_m = next((m["id"] for m in models if m.get("kind") == "text"), "")
        if txt_m:
            def_txt = txt_m
    with transaction() as con:
        con.execute(
            """
            UPDATE upstreams SET
                models_json = ?, models_synced_at = ?,
                default_image_model = ?, default_text_model = ?, updated_at = ?
            WHERE id = ?
            """,
            (json.dumps(models, ensure_ascii=False), ts, def_img, def_txt, ts, upstream_id),
        )
    return {"upstream": get_upstream(upstream_id, include_secret=False), "models": models}


def test_upstream(upstream_id: str) -> dict[str, Any]:
    up = get_upstream(upstream_id, include_secret=True)
    if not up:
        raise KeyError("上游不存在")
    adapter = get_adapter(up)
    t0 = time.perf_counter()
    try:
        res = adapter.test_connection()
        res["ok"] = True
        res["message"] = f"连通成功，发现 {len(res.get('models') or [])} 个模型"
    except Exception as exc:
        res = {"ok": False, "message": str(exc), "models": []}
    res["latency_ms"] = int((time.perf_counter() - t0) * 1000)
    models = res.get("models")
    if isinstance(models, list) and models:
        ts = now_ts()
        with transaction() as con:
            con.execute(
                "UPDATE upstreams SET models_json = ?, models_synced_at = ?, updated_at = ? WHERE id = ?",
                (json.dumps(models, ensure_ascii=False), ts, ts, upstream_id),
            )
    return res
