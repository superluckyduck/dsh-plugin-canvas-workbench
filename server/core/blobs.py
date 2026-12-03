"""Content-addressed blob storage and on-demand WebP thumbnail generator."""
from __future__ import annotations

import base64
import hashlib
import io
import mimetypes
import re
from pathlib import Path
from typing import Any

from PIL import Image, ImageOps

from core.db import connect, now_ts, transaction
from core.paths import blobs_dir, db_path, thumbs_dir

_EXT_BY_MIME = {
    "image/png": "png",
    "image/jpeg": "jpg",
    "image/jpg": "jpg",
    "image/webp": "webp",
    "image/gif": "gif",
}
_MIME_BY_EXT = {
    "png": "image/png",
    "jpg": "image/jpeg",
    "jpeg": "image/jpeg",
    "webp": "image/webp",
    "gif": "image/gif",
}

_DATA_URL_RE = re.compile(r"^data:([^;]+);base64,(.+)$", re.DOTALL)


def sniff_image_type(data: bytes, fallback_mime: str = "image/png") -> tuple[str, str]:
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png", "png"
    if data[:3] == b"\xff\xd8\xff":
        return "image/jpeg", "jpg"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp", "webp"
    if data[:6] in (b"GIF87a", b"GIF89a"):
        return "image/gif", "gif"
    m = (fallback_mime or "image/png").split(";")[0].strip().lower()
    ext = _EXT_BY_MIME.get(m, "png")
    return _MIME_BY_EXT.get(ext, "image/png"), ext


def decode_data_url(raw: str) -> tuple[bytes, str]:
    m = _DATA_URL_RE.match(raw.strip())
    if not m:
        # Try bare base64
        data = base64.b64decode(raw.strip())
        mime, _ = sniff_image_type(data)
        return data, mime
    mime = m.group(1).strip().lower()
    data = base64.b64decode(m.group(2))
    real_mime, _ = sniff_image_type(data, mime)
    return data, real_mime


def blob_urls(sha256: str) -> dict[str, str]:
    return {
        "url": f"/api/blobs/{sha256}",
        "thumb_url": f"/api/blobs/{sha256}/thumb",
        "preview_url": f"/api/blobs/{sha256}/preview",
    }


def _blob_fs_path(sha256: str, ext: str) -> Path:
    sub = blobs_dir() / sha256[:2]
    sub.mkdir(parents=True, exist_ok=True)
    return sub / f"{sha256}.{ext}"


def save_bytes(data: bytes, mime: str | None = None, filename: str | None = None) -> dict[str, Any]:
    if not data:
        raise ValueError("空文件内容")
    guessed = mime
    if not guessed and filename:
        guessed, _ = mimetypes.guess_type(filename)
    real_mime, ext = sniff_image_type(data, guessed or "image/png")
    sha = hashlib.sha256(data).hexdigest()

    width, height = 0, 0
    try:
        with Image.open(io.BytesIO(data)) as im:
            im = ImageOps.exif_transpose(im)
            width, height = im.size
    except Exception:
        pass

    dest = _blob_fs_path(sha, ext)
    if not dest.exists():
        tmp = dest.with_suffix(f".{ext}.tmp")
        tmp.write_bytes(data)
        tmp.replace(dest)

    ts = now_ts()
    with transaction() as con:
        con.execute(
            """
            INSERT INTO blobs(sha256, ext, mime, bytes, width, height, created_at)
            VALUES(?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(sha256) DO UPDATE SET
                width = CASE WHEN excluded.width > 0 THEN excluded.width ELSE blobs.width END,
                height = CASE WHEN excluded.height > 0 THEN excluded.height ELSE blobs.height END
            """,
            (sha, ext, real_mime, len(data), width, height, ts),
        )

    return {
        "sha256": sha,
        "ext": ext,
        "mime": real_mime,
        "bytes": len(data),
        "width": width,
        "height": height,
        **blob_urls(sha),
    }


def save_file(src: Path, mime: str | None = None) -> dict[str, Any]:
    return save_bytes(src.read_bytes(), mime=mime, filename=src.name)


def get_blob_info(sha256: str) -> dict[str, Any] | None:
    if not sha256 or not re.fullmatch(r"[0-9a-f]{64}", sha256):
        return None
    con = connect()
    try:
        row = con.execute("SELECT * FROM blobs WHERE sha256 = ?", (sha256,)).fetchone()
    finally:
        con.close()
    if not row:
        return None
    d = dict(row)
    d["path"] = _blob_fs_path(d["sha256"], d["ext"])
    d.update(blob_urls(d["sha256"]))
    return d


def get_blob_bytes(sha256: str) -> tuple[bytes, str] | None:
    info = get_blob_info(sha256)
    if not info or not info["path"].exists():
        return None
    return info["path"].read_bytes(), info["mime"]


def ensure_thumb(sha256: str, variant: str = "card") -> Path | None:
    info = get_blob_info(sha256)
    if not info or not info["path"].exists():
        return None
    max_side = 360 if variant == "card" else 960
    suffix = "c" if variant == "card" else "p"
    out = thumbs_dir() / f"{sha256[:2]}" / f"{sha256}_{suffix}.webp"
    if out.exists():
        return out
    out.parent.mkdir(parents=True, exist_ok=True)
    try:
        with Image.open(info["path"]) as im:
            im = ImageOps.exif_transpose(im)
            if im.mode not in ("RGB", "RGBA"):
                im = im.convert("RGBA" if "A" in im.getbands() else "RGB")
            im.thumbnail((max_side, max_side), Image.Resampling.LANCZOS)
            tmp = out.with_suffix(".webp.tmp")
            im.save(tmp, format="WEBP", quality=82, method=4)
            tmp.replace(out)
        return out
    except Exception:
        return info["path"]


def storage_stats() -> dict[str, Any]:
    con = connect()
    try:
        row = con.execute("SELECT COUNT(*) AS cnt, COALESCE(SUM(bytes), 0) AS total_bytes FROM blobs").fetchone()
        asset_cnt = con.execute("SELECT COUNT(*) FROM assets WHERE deleted_at IS NULL").fetchone()[0]
        hist_cnt = con.execute("SELECT COUNT(*) FROM history WHERE deleted_at IS NULL").fetchone()[0]
        lib_cnt = con.execute("SELECT COUNT(*) FROM libraries").fetchone()[0]
        prompt_cnt = con.execute("SELECT COUNT(*) FROM prompts WHERE deleted_at IS NULL").fetchone()[0]
        board_cnt = con.execute("SELECT COUNT(*) FROM boards").fetchone()[0]
        upstream_cnt = con.execute("SELECT COUNT(*) FROM upstreams").fetchone()[0]
    finally:
        con.close()
    db_file = db_path()
    db_bytes = db_file.stat().st_size if db_file.exists() else 0
    wal = db_file.with_name(db_file.name + "-wal")
    if wal.exists():
        db_bytes += wal.stat().st_size
    return {
        "data_home": str(db_file.parent),
        "db_path": str(db_file),
        "db_bytes": db_bytes,
        "blob_count": row["cnt"],
        "blob_bytes": row["total_bytes"],
        "blobs_count": row["cnt"],
        "blobs_bytes": row["total_bytes"],
        "assets_count": asset_cnt,
        "libraries_count": lib_cnt,
        "history_count": hist_cnt,
        "prompts_count": prompt_cnt,
        "boards_count": board_cnt,
        "upstreams_count": upstream_cnt,
    }
