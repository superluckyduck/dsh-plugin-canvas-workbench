"""Content-addressed binary blob endpoints."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, File, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, Response

from core.blobs import decode_data_url, ensure_thumb, get_blob_info, save_bytes

router = APIRouter(tags=["blobs"])

_CACHE_HEADERS = {"Cache-Control": "public, max-age=31536000, immutable"}


@router.post("/api/blobs")
async def upload_blob(request: Request, file: UploadFile | None = File(default=None)) -> dict[str, Any]:
    if file is not None:
        data = await file.read()
        if not data:
            raise HTTPException(status_code=400, detail="上传文件为空")
        if len(data) > 30 * 1024 * 1024:
            raise HTTPException(status_code=413, detail="文件不能超过 30 MB")
        info = save_bytes(data, mime=file.content_type or "", filename=file.filename or "")
        return {"blob": info}

    try:
        body = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="请通过 multipart file 或 JSON data_url 上传")
    data_url = str(body.get("data_url") or "")
    if not data_url:
        raise HTTPException(status_code=400, detail="缺少 data_url")
    data, mime = decode_data_url(data_url)
    info = save_bytes(data, mime=mime, filename=str(body.get("filename") or ""))
    return {"blob": info}


@router.get("/api/blobs/{sha}")
def serve_blob(sha: str) -> Response:
    info = get_blob_info(sha)
    if not info:
        raise HTTPException(status_code=404, detail="资源不存在")
    fp = info["path"]
    if not fp.exists():
        raise HTTPException(status_code=404, detail="底层文件缺失")
    return FileResponse(fp, media_type=info["mime"], headers=_CACHE_HEADERS)


@router.get("/api/blobs/{sha}/download")
def download_blob(sha: str) -> Response:
    info = get_blob_info(sha)
    if not info:
        raise HTTPException(status_code=404, detail="资源不存在")
    fp = info["path"]
    if not fp.exists():
        raise HTTPException(status_code=404, detail="底层文件缺失")
    return FileResponse(fp, media_type=info["mime"], filename=f"{sha[:12]}.{info['ext']}")


@router.get("/api/blobs/{sha}/meta")
def blob_meta(sha: str) -> dict[str, Any]:
    info = get_blob_info(sha)
    if not info:
        raise HTTPException(status_code=404, detail="资源不存在")
    info.pop("path", None)
    return {"blob": info}


@router.get("/api/blobs/{sha}/thumb")
def serve_thumb(sha: str) -> Response:
    p = ensure_thumb(sha, "card")
    if not p:
        raise HTTPException(status_code=404, detail="缩略图不可用")
    return FileResponse(p, media_type="image/webp", headers=_CACHE_HEADERS)


@router.get("/api/blobs/{sha}/preview")
def serve_preview(sha: str) -> Response:
    p = ensure_thumb(sha, "preview")
    if not p:
        raise HTTPException(status_code=404, detail="预览图不可用")
    return FileResponse(p, media_type="image/webp", headers=_CACHE_HEADERS)
