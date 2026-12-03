"""Unified generation history, favorites, ZIP download, and promote-to-library endpoints."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, Field

from core.blobs import get_blob_info
from services import assets_svc, history_svc
from services.jobs_svc import build_zip_bytes

router = APIRouter(tags=["history"])


class PromoteReq(BaseModel):
    library_id: str
    title: str = ""
    categories: list[str] = Field(default_factory=list)
    tags: list[str] = Field(default_factory=list)


class ZipReq(BaseModel):
    blob_shas: list[str] = Field(default_factory=list)
    history_ids: list[str] = Field(default_factory=list)


@router.get("/api/history")
def list_history(
    source_page: str = "",
    upstream_id: str = "",
    model: str = "",
    favorite: bool | None = None,
    q: str = "",
    limit: int = 60,
    offset: int = 0,
) -> dict[str, Any]:
    return history_svc.list_history(
        source_page=source_page,
        upstream_id=upstream_id,
        model=model,
        favorite=favorite,
        q=q,
        limit=limit,
        offset=offset,
    )


@router.get("/api/history/{history_id}")
def get_history(history_id: str) -> dict[str, Any]:
    item = history_svc.get_history_item(history_id)
    if not item:
        raise HTTPException(status_code=404, detail="历史记录不存在")
    return {"item": item}


@router.post("/api/history/{history_id}/favorite")
def toggle_favorite(history_id: str, body: dict[str, Any] | None = None) -> dict[str, Any]:
    fav = body.get("favorite") if isinstance(body, dict) and "favorite" in body else None
    item = history_svc.toggle_favorite(history_id, favorite=fav)
    if not item:
        raise HTTPException(status_code=404, detail="历史记录不存在")
    return {"item": item}


@router.delete("/api/history/{history_id}")
def delete_history(history_id: str, hard: bool = False) -> dict[str, Any]:
    if not history_svc.delete_history(history_id, hard=hard):
        raise HTTPException(status_code=404, detail="历史记录不存在")
    return {"ok": True}


@router.post("/api/history/{history_id}/promote")
def promote_to_asset(history_id: str, body: PromoteReq) -> dict[str, Any]:
    item = history_svc.get_history_item(history_id)
    if not item or not item.get("output_blob_sha"):
        raise HTTPException(status_code=404, detail="该历史记录没有可入库的图片")
    binfo = get_blob_info(item["output_blob_sha"])
    if not binfo:
        raise HTTPException(status_code=404, detail="图片底层资源缺失")
    title = body.title.strip() or (item["prompt"][:36] if item.get("prompt") else f"作品 {history_id[-6:]}")
    try:
        asset = assets_svc.create_asset(
            library_id=body.library_id,
            title=title,
            kind="image",
            description=item.get("prompt", ""),
            blob_info=binfo,
            categories=body.categories,
            tags=body.tags or ([item["model"]] if item.get("model") else []),
            meta={"from_history_id": history_id, "upstream_name": item.get("upstream_name", "")},
        )
    except KeyError:
        raise HTTPException(status_code=404, detail="目标素材库不存在")
    return {"asset": asset}


@router.post("/api/history/zip")
def download_zip(body: ZipReq) -> Response:
    shas = list(body.blob_shas)
    for hid in body.history_ids:
        item = history_svc.get_history_item(hid)
        if item and item.get("output_blob_sha"):
            shas.append(item["output_blob_sha"])
    dedup = list(dict.fromkeys(s for s in shas if s))
    if not dedup:
        raise HTTPException(status_code=400, detail="没有可打包的图片")
    data = build_zip_bytes(dedup)
    return Response(
        content=data,
        media_type="application/zip",
        headers={"Content-Disposition": 'attachment; filename="canvas-workbench-images.zip"'},
    )
