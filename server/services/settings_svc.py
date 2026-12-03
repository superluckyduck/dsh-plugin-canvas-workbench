"""Unified global settings backed by SQLite `settings` table."""
from __future__ import annotations

import json
from typing import Any

from core.db import connect, now_ts, transaction
from core.paths import exports_dir

DEFAULT_SETTINGS: dict[str, Any] = {
    "default_ratio": "3:4",
    "default_size": "1024x1536",
    "workers": 3,
    "export_dir": "",
    "dsh_provider": "",
    "dsh_model": "",
    "auto_save_history": True,
    "theme": "auto",
    "use_system_proxy": False,
}


def get_all_settings() -> dict[str, Any]:
    con = connect()
    try:
        rows = con.execute("SELECT key, value_json FROM settings").fetchall()
    finally:
        con.close()
    merged = dict(DEFAULT_SETTINGS)
    for row in rows:
        try:
            merged[row["key"]] = json.loads(row["value_json"])
        except Exception:
            pass
    if not merged.get("export_dir"):
        merged["export_dir"] = str(exports_dir())
    return merged


def get_setting(key: str, default: Any = None) -> Any:
    all_s = get_all_settings()
    return all_s.get(key, default)


def update_settings(patch: dict[str, Any]) -> dict[str, Any]:
    ts = now_ts()
    with transaction() as con:
        for k, v in patch.items():
            if k not in DEFAULT_SETTINGS:
                continue
            if k == "workers":
                try:
                    v = max(1, min(16, int(v)))
                except Exception:
                    v = 3
            con.execute(
                """
                INSERT INTO settings(key, value_json, updated_at) VALUES(?, ?, ?)
                ON CONFLICT(key) DO UPDATE SET value_json = excluded.value_json, updated_at = excluded.updated_at
                """,
                (k, json.dumps(v, ensure_ascii=False), ts),
            )
    return get_all_settings()
