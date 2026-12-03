"""Unified SQLite database layer for Canvas Image Workbench."""
from __future__ import annotations

import contextlib
import sqlite3
import threading
import time
from typing import Iterator

from core.paths import db_path

_INIT_LOCK = threading.Lock()
_INITIALIZED_PATH: str | None = None

SCHEMA_SQL = """
PRAGMA journal_mode=WAL;
PRAGMA foreign_keys=ON;
PRAGMA busy_timeout=10000;

CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value_json TEXT NOT NULL,
    updated_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS upstreams (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    adapter_type TEXT NOT NULL DEFAULT 'openai',
    base_url TEXT NOT NULL DEFAULT '',
    api_key TEXT NOT NULL DEFAULT '',
    default_image_model TEXT NOT NULL DEFAULT '',
    default_text_model TEXT NOT NULL DEFAULT '',
    config_json TEXT NOT NULL DEFAULT '{}',
    models_json TEXT NOT NULL DEFAULT '[]',
    models_synced_at REAL DEFAULT 0,
    is_default INTEGER NOT NULL DEFAULT 0,
    enabled INTEGER NOT NULL DEFAULT 1,
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS blobs (
    sha256 TEXT PRIMARY KEY,
    ext TEXT NOT NULL,
    mime TEXT NOT NULL,
    bytes INTEGER NOT NULL DEFAULT 0,
    width INTEGER NOT NULL DEFAULT 0,
    height INTEGER NOT NULL DEFAULT 0,
    created_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS libraries (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    facet TEXT NOT NULL DEFAULT 'general',
    icon TEXT NOT NULL DEFAULT 'folder',
    sort INTEGER NOT NULL DEFAULT 0,
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS categories (
    id TEXT PRIMARY KEY,
    library_id TEXT NOT NULL REFERENCES libraries(id) ON DELETE CASCADE,
    parent_id TEXT DEFAULT NULL REFERENCES categories(id) ON DELETE SET NULL,
    name TEXT NOT NULL,
    sort INTEGER NOT NULL DEFAULT 0,
    created_at REAL NOT NULL,
    UNIQUE(library_id, name)
);

CREATE TABLE IF NOT EXISTS tags (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    created_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS assets (
    id TEXT PRIMARY KEY,
    library_id TEXT NOT NULL REFERENCES libraries(id) ON DELETE CASCADE,
    kind TEXT NOT NULL DEFAULT 'image',
    facet TEXT NOT NULL DEFAULT 'general',
    title TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    text_content TEXT NOT NULL DEFAULT '',
    blob_sha TEXT DEFAULT NULL REFERENCES blobs(sha256) ON DELETE SET NULL,
    mime TEXT NOT NULL DEFAULT '',
    width INTEGER NOT NULL DEFAULT 0,
    height INTEGER NOT NULL DEFAULT 0,
    meta_json TEXT NOT NULL DEFAULT '{}',
    deleted_at REAL DEFAULT NULL,
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS asset_categories (
    asset_id TEXT NOT NULL REFERENCES assets(id) ON DELETE CASCADE,
    category_id TEXT NOT NULL REFERENCES categories(id) ON DELETE CASCADE,
    PRIMARY KEY(asset_id, category_id)
);

CREATE TABLE IF NOT EXISTS asset_tags (
    asset_id TEXT NOT NULL REFERENCES assets(id) ON DELETE CASCADE,
    tag_id TEXT NOT NULL REFERENCES tags(id) ON DELETE CASCADE,
    PRIMARY KEY(asset_id, tag_id)
);

CREATE TABLE IF NOT EXISTS prompts (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    body TEXT NOT NULL,
    kind TEXT NOT NULL DEFAULT 'image',
    category TEXT NOT NULL DEFAULT '',
    tags_json TEXT NOT NULL DEFAULT '[]',
    vars_json TEXT NOT NULL DEFAULT '[]',
    scope TEXT NOT NULL DEFAULT 'global',
    builtin INTEGER NOT NULL DEFAULT 0,
    version INTEGER NOT NULL DEFAULT 1,
    deleted_at REAL DEFAULT NULL,
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS prompt_versions (
    id TEXT PRIMARY KEY,
    prompt_id TEXT NOT NULL REFERENCES prompts(id) ON DELETE CASCADE,
    version INTEGER NOT NULL,
    title TEXT NOT NULL,
    body TEXT NOT NULL,
    note TEXT NOT NULL DEFAULT '',
    created_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS history (
    id TEXT PRIMARY KEY,
    source_page TEXT NOT NULL DEFAULT 'canvas',
    batch_id TEXT NOT NULL DEFAULT '',
    upstream_id TEXT NOT NULL DEFAULT '',
    upstream_name TEXT NOT NULL DEFAULT '',
    model TEXT NOT NULL DEFAULT '',
    mode TEXT NOT NULL DEFAULT 'generate',
    prompt TEXT NOT NULL DEFAULT '',
    negative_prompt TEXT NOT NULL DEFAULT '',
    size TEXT NOT NULL DEFAULT '',
    ratio TEXT NOT NULL DEFAULT '',
    input_blobs_json TEXT NOT NULL DEFAULT '[]',
    output_blob_sha TEXT DEFAULT NULL REFERENCES blobs(sha256) ON DELETE SET NULL,
    width INTEGER NOT NULL DEFAULT 0,
    height INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'done',
    error TEXT NOT NULL DEFAULT '',
    elapsed_ms INTEGER NOT NULL DEFAULT 0,
    meta_json TEXT NOT NULL DEFAULT '{}',
    favorite INTEGER NOT NULL DEFAULT 0,
    deleted_at REAL DEFAULT NULL,
    created_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS boards (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    content_json TEXT NOT NULL DEFAULT '{}',
    thumb_blob_sha TEXT DEFAULT NULL REFERENCES blobs(sha256) ON DELETE SET NULL,
    node_count INTEGER NOT NULL DEFAULT 0,
    revision INTEGER NOT NULL DEFAULT 1,
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS panel_drafts (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    payload_json TEXT NOT NULL DEFAULT '{}',
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_assets_lib_del ON assets(library_id, deleted_at, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_assets_facet_del ON assets(facet, deleted_at);
CREATE INDEX IF NOT EXISTS idx_assets_blob ON assets(blob_sha);
CREATE INDEX IF NOT EXISTS idx_asset_cat_cat ON asset_categories(category_id);
CREATE INDEX IF NOT EXISTS idx_asset_tag_tag ON asset_tags(tag_id);
CREATE INDEX IF NOT EXISTS idx_history_page_time ON history(source_page, deleted_at, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_history_time ON history(deleted_at, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_prompts_kind_del ON prompts(kind, deleted_at);
"""


def _open_raw() -> sqlite3.Connection:
    p = db_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(p), timeout=15.0, check_same_thread=False)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys=ON;")
    con.execute("PRAGMA busy_timeout=10000;")
    return con


def init_db(force: bool = False) -> None:
    global _INITIALIZED_PATH
    cur = str(db_path())
    if not force and _INITIALIZED_PATH == cur:
        return
    with _INIT_LOCK:
        if not force and _INITIALIZED_PATH == cur:
            return
        con = _open_raw()
        try:
            con.executescript(SCHEMA_SQL)
            con.commit()
        finally:
            con.close()
        _INITIALIZED_PATH = cur


def connect() -> sqlite3.Connection:
    init_db()
    return _open_raw()


@contextlib.contextmanager
def transaction() -> Iterator[sqlite3.Connection]:
    con = connect()
    try:
        yield con
        con.commit()
    except Exception:
        con.rollback()
        raise
    finally:
        con.close()


def now_ts() -> float:
    return time.time()
