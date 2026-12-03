"""Upstreams CRUD, global settings, and storage stats endpoints."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from core.blobs import storage_stats
from providers.base import ADAPTER_SCHEMAS
from services import settings_svc, upstreams_svc
from services.jobs_svc import error_detail

router = APIRouter(tags=["upstreams"])


class UpstreamCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    adapter_type: str = "openai"
    base_url: str = ""
    api_key: str = ""
    default_image_model: str = ""
    default_text_model: str = ""
    config: dict[str, Any] = Field(default_factory=dict)
    is_default: bool = False
    enabled: bool = True


class UpstreamPatch(BaseModel):
    name: str | None = None
    adapter_type: str | None = None
    base_url: str | None = None
    api_key: str | None = None
    clear_api_key: bool = False
    default_image_model: str | None = None
    default_text_model: str | None = None
    config: dict[str, Any] | None = None
    is_default: bool | None = None
    enabled: bool | None = None


@router.get("/api/upstreams/schemas")
def get_adapter_schemas() -> dict[str, Any]:
    return {"schemas": ADAPTER_SCHEMAS}


@router.get("/api/upstreams")
def list_upstreams(enabled_only: bool = False) -> dict[str, Any]:
    return {"items": upstreams_svc.list_upstreams(include_secret=False, enabled_only=enabled_only)}


@router.post("/api/upstreams")
def create_upstream(body: UpstreamCreate) -> dict[str, Any]:
    item = upstreams_svc.create_upstream(body.model_dump())
    return {"item": item}


@router.patch("/api/upstreams/{upstream_id}")
def patch_upstream(upstream_id: str, body: UpstreamPatch) -> dict[str, Any]:
    patch = {k: v for k, v in body.model_dump().items() if v is not None or k == "clear_api_key"}
    item = upstreams_svc.update_upstream(upstream_id, patch)
    if not item:
        raise HTTPException(status_code=404, detail="上游不存在")
    return {"item": item}


@router.post("/api/upstreams/{upstream_id}/default")
def make_default(upstream_id: str) -> dict[str, Any]:
    item = upstreams_svc.set_default_upstream(upstream_id)
    if not item:
        raise HTTPException(status_code=404, detail="上游不存在")
    return {"item": item}


@router.delete("/api/upstreams/{upstream_id}")
def remove_upstream(upstream_id: str) -> dict[str, Any]:
    ok = upstreams_svc.delete_upstream(upstream_id)
    if not ok:
        raise HTTPException(status_code=404, detail="上游不存在")
    return {"ok": True}


@router.post("/api/upstreams/{upstream_id}/test")
def test_upstream(upstream_id: str) -> dict[str, Any]:
    try:
        return upstreams_svc.test_upstream(upstream_id)
    except KeyError:
        raise HTTPException(status_code=404, detail="上游不存在")


@router.post("/api/upstreams/{upstream_id}/sync-models")
def sync_models(upstream_id: str) -> dict[str, Any]:
    try:
        return upstreams_svc.sync_upstream_models(upstream_id)
    except KeyError:
        raise HTTPException(status_code=404, detail="上游不存在")
    except Exception as exc:
        raise HTTPException(status_code=502, detail=error_detail(exc))


@router.get("/api/settings")
def get_settings() -> dict[str, Any]:
    return {"settings": settings_svc.get_all_settings()}


@router.patch("/api/settings")
def patch_settings(patch: dict[str, Any]) -> dict[str, Any]:
    from providers import net

    net.invalidate()
    return {"settings": settings_svc.update_settings(patch)}


@router.get("/api/storage/stats")
def get_storage_stats() -> dict[str, Any]:
    return storage_stats()
