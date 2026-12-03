"""Catalog preview images for Panel mode.

The handraw-style catalogs only carry ids and Chinese/English descriptions in
`data/catalog.json`; the ~576 preview images live in the upstream GitHub
repository and were deliberately kept out of the published package (see the old
workbench: "首次安装时 repo_images 是空的（这 500 多张图不进发布包）"). That is
why a fresh install shows gradient placeholders instead of pictures.

This module keeps a local mirror under `DATA_HOME/catalog-images/` and refills it
in the background, so the picker fills in instead of staying empty forever.
"""
from __future__ import annotations

import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Iterable

import httpx

from core.paths import catalog_images_dir
from services import composer_svc

SOURCE_BASE = "https://raw.githubusercontent.com/yang0/handraw-style/main/"
KINDS = ("styles", "layouts", "colors")

_lock = threading.Lock()
_state: dict[str, Any] = {
    "running": False,
    "downloaded": 0,
    "failed": 0,
    "last_error": "",
    "started_at": 0.0,
    "finished_at": 0.0,
}


def rel_of(item: dict[str, Any] | None) -> str:
    """`images/individual/FA/FA-001.webp` -> `individual/FA/FA-001.webp`."""
    raw = str((item or {}).get("img") or "").strip().replace("\\", "/")
    if not raw:
        return ""
    while raw.startswith("./"):
        raw = raw[2:]
    if raw.startswith("images/"):
        raw = raw[len("images/"):]
    return raw.lstrip("/")


def local_path(rel: str) -> Path:
    return catalog_images_dir() / rel


def resolve(rel: str) -> Path | None:
    """Path-safe lookup for the HTTP route; None when missing or traversing."""
    rel = str(rel or "").replace("\\", "/").strip().lstrip("/")
    if not rel or ".." in rel.split("/"):
        return None
    root = catalog_images_dir().resolve()
    target = (root / rel).resolve()
    try:
        target.relative_to(root)
    except ValueError:
        return None
    return target if target.is_file() else None


def entries() -> list[tuple[str, str]]:
    """[(rel, remote_url)] for every catalog item that declares an image."""
    catalog = composer_svc.load_catalog()
    out: list[tuple[str, str]] = []
    seen: set[str] = set()
    for kind in KINDS:
        for item in catalog.get(kind) or []:
            rel = rel_of(item)
            if not rel or rel in seen:
                continue
            seen.add(rel)
            out.append((rel, SOURCE_BASE + "images/" + rel))
    return out


def _have(rows: Iterable[tuple[str, str]]) -> int:
    n = 0
    for rel, _url in rows:
        if local_path(rel).is_file():
            n += 1
    return n


def progress() -> dict[str, Any]:
    catalog = composer_svc.load_catalog()
    by_kind: dict[str, dict[str, int]] = {}
    total = have = 0
    for kind in KINDS:
        rows = [rel_of(item) for item in (catalog.get(kind) or [])]
        rows = [rel for rel in rows if rel]
        k_total = len(rows)
        k_have = sum(1 for rel in rows if local_path(rel).is_file())
        by_kind[kind] = {"total": k_total, "have": k_have, "missing": k_total - k_have}
        total += k_total
        have += k_have
    with _lock:
        snap = dict(_state)
    return {
        "total": total,
        "have": have,
        "missing": max(0, total - have),
        "ready": total == 0 or have >= total,
        "running": bool(snap["running"]),
        "downloaded": int(snap["downloaded"]),
        "failed": int(snap["failed"]),
        "last_error": snap["last_error"],
        "by_kind": by_kind,
        "source": SOURCE_BASE,
    }


_thread_local = threading.local()


def _client() -> httpx.Client:
    """One keep-alive client per worker thread (cheap, and avoids shared state)."""
    client = getattr(_thread_local, "client", None)
    if client is None:
        client = httpx.Client(timeout=30.0, follow_redirects=True, trust_env=False)
        _thread_local.client = client
    return client


def _fetch_one(rel: str, url: str, attempts: int = 3) -> bool:
    dest = local_path(rel)
    if dest.is_file():
        return True
    last: Exception | None = None
    for n in range(attempts):
        try:
            resp = _client().get(url)
            if resp.status_code == 404:
                with _lock:
                    _state["last_error"] = f"{rel}: 404"
                return False
            if resp.status_code != 200 or not resp.content:
                raise httpx.HTTPStatusError(
                    f"HTTP {resp.status_code}", request=resp.request, response=resp
                )
            dest.parent.mkdir(parents=True, exist_ok=True)
            tmp = dest.with_suffix(dest.suffix + ".part")
            tmp.write_bytes(resp.content)
            tmp.replace(dest)
            return True
        except Exception as exc:  # transient TLS/EOF: retry with a beat
            last = exc
            if n + 1 < attempts:
                time.sleep(0.4 * (n + 1))
    with _lock:
        _state["last_error"] = f"{rel}: {type(last).__name__}: {last}"
    return False


def sync_missing(*, workers: int = 6, force: bool = False) -> dict[str, Any]:
    """Download every preview that is not on disk yet. Safe to call repeatedly."""
    rows = entries()
    todo = [(rel, url) for rel, url in rows if force and rel and url] if force else [
        (rel, url) for rel, url in rows if not local_path(rel).is_file()
    ]
    with _lock:
        if _state["running"] and not force:
            return progress()
        _state.update(running=True, downloaded=0, failed=0, last_error="")
        _state["started_at"] = time.time()

    def work(chunk: tuple[str, str]) -> bool:
        return _fetch_one(chunk[0], chunk[1])

    try:
        if todo:
            with ThreadPoolExecutor(max_workers=max(1, min(16, workers))) as pool:
                for ok in pool.map(work, todo):
                    with _lock:
                        _state["downloaded" if ok else "failed"] = int(
                            _state["downloaded" if ok else "failed"]
                        ) + 1
    finally:
        with _lock:
            _state["running"] = False
            _state["finished_at"] = time.time()
    return progress()


def ensure_background(*, workers: int = 8) -> bool:
    """Start a one-shot background refill when previews are missing."""
    with _lock:
        if _state["running"]:
            return False
    rows = entries()
    if all(local_path(rel).is_file() for rel, _url in rows):
        return False
    threading.Thread(
        target=sync_missing,
        kwargs={"workers": workers},
        name="catalog-images-sync",
        daemon=True,
    ).start()
    return True
