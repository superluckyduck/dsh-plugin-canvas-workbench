"""Unified Asset Library, Categories, Tags, and Generic Folder Import API."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, Field

from core.blobs import get_blob_info, save_bytes
from services import assets_svc

router = APIRouter(tags=["assets"])


class LibraryCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    facet: str = "general"
    description: str = ""
    icon: str = "folder"
    sort: int = 0


class LibraryPatch(BaseModel):
    name: str | None = None
    facet: str | None = None
    description: str | None = None
    icon: str | None = None
    sort: int | None = None


class CategoryCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=80)
    sort: int = 0


class TextAssetCreate(BaseModel):
    library_id: str
    title: str
    text_content: str
    description: str = ""
    facet: str = "prompt"
    categories: list[str] = Field(default_factory=list)
    tags: list[str] = Field(default_factory=list)


class FromBlobAssetCreate(BaseModel):
    library_id: str
    blob_sha: str
    title: str = "未命名图片"
    description: str = ""
    facet: str | None = None
    categories: list[str] = Field(default_factory=list)
    tags: list[str] = Field(default_factory=list)


class AssetPatch(BaseModel):
    library_id: str | None = None
    title: str | None = None
    description: str | None = None
    text_content: str | None = None
    facet: str | None = None
    categories: list[str] | None = None
    tags: list[str] | None = None


class AssetIdsBody(BaseModel):
    ids: list[str] = Field(default_factory=list)


class ImportFolderBody(BaseModel):
    folder_path: str
    category_from_subfolder: bool = True
    extra_tags: list[str] = Field(default_factory=list)
    max_files: int = 2000


@router.get("/api/facets")
def list_facets() -> dict[str, Any]:
    return {"items": assets_svc.FACET_META}


@router.get("/api/libraries")
def list_libraries() -> dict[str, Any]:
    return {"items": assets_svc.list_libraries()}


@router.post("/api/libraries")
def create_library(body: LibraryCreate) -> dict[str, Any]:
    return {"item": assets_svc.create_library(**body.model_dump())}


@router.patch("/api/libraries/{library_id}")
def patch_library(library_id: str, body: LibraryPatch) -> dict[str, Any]:
    patch = {k: v for k, v in body.model_dump().items() if v is not None}
    item = assets_svc.update_library(library_id, patch)
    if not item:
        raise HTTPException(status_code=404, detail="素材库不存在")
    return {"item": item}


@router.delete("/api/libraries/{library_id}")
def remove_library(library_id: str) -> dict[str, Any]:
    if not assets_svc.delete_library(library_id):
        raise HTTPException(status_code=404, detail="素材库不存在")
    return {"ok": True}


@router.post("/api/libraries/{library_id}/categories")
def create_category(library_id: str, body: CategoryCreate) -> dict[str, Any]:
    return {"item": assets_svc.create_category(library_id, body.name, sort=body.sort)}


@router.delete("/api/categories/{category_id}")
def remove_category(category_id: str) -> dict[str, Any]:
    if not assets_svc.delete_category(category_id):
        raise HTTPException(status_code=404, detail="分类不存在")
    return {"ok": True}


@router.post("/api/libraries/{library_id}/import-folder")
def import_folder(library_id: str, body: ImportFolderBody) -> dict[str, Any]:
    try:
        return assets_svc.import_local_folder(
            folder_path=body.folder_path,
            library_id=library_id,
            category_from_subfolder=body.category_from_subfolder,
            extra_tags=body.extra_tags,
            max_files=body.max_files,
        )
    except KeyError:
        raise HTTPException(status_code=404, detail="目标素材库不存在")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/api/tags")
def list_tags(limit: int = 120) -> dict[str, Any]:
    return {"items": assets_svc.list_tags(limit=limit)}


@router.get("/api/assets")
def list_assets(
    library_id: str = "",
    facet: str = "",
    kind: str = "",
    category_id: str = "",
    category_name: str = "",
    tag: str = "",
    q: str = "",
    deleted: bool = False,
    limit: int = 60,
    offset: int = 0,
) -> dict[str, Any]:
    return assets_svc.list_assets(
        library_id=library_id,
        facet=facet,
        kind=kind,
        category_id=category_id,
        category_name=category_name,
        tag=tag,
        q=q,
        deleted=deleted,
        limit=limit,
        offset=offset,
    )


@router.get("/api/assets/{asset_id}")
def get_asset(asset_id: str) -> dict[str, Any]:
    item = assets_svc.get_asset(asset_id)
    if not item:
        raise HTTPException(status_code=404, detail="素材不存在")
    return {"item": item}


@router.post("/api/assets/upload")
async def upload_asset(
    file: UploadFile = File(...),
    library_id: str = Form(...),
    title: str = Form(""),
    description: str = Form(""),
    facet: str = Form(""),
    categories: str = Form(""),
    tags: str = Form(""),
) -> dict[str, Any]:
    data = await file.read()
    if not data:
        raise HTTPException(status_code=400, detail="上传文件为空")
    if len(data) > 30 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="文件不能超过 30 MB")
    binfo = save_bytes(data, mime=file.content_type or "", filename=file.filename or "")
    cat_list = [c.strip() for c in categories.split(",") if c.strip()]
    tag_list = [t.strip() for t in tags.split(",") if t.strip()]
    try:
        item = assets_svc.create_asset(
            library_id=library_id,
            title=title.strip() or (file.filename or "上传图片"),
            kind="image",
            facet=facet.strip() or None,
            description=description,
            blob_info=binfo,
            categories=cat_list,
            tags=tag_list,
        )
    except KeyError:
        raise HTTPException(status_code=404, detail="素材库不存在")
    return {"item": item}


@router.post("/api/assets/text")
def create_text_asset(body: TextAssetCreate) -> dict[str, Any]:
    try:
        item = assets_svc.create_asset(
            library_id=body.library_id,
            title=body.title,
            kind="text",
            facet=body.facet,
            description=body.description,
            text_content=body.text_content,
            categories=body.categories,
            tags=body.tags,
        )
    except KeyError:
        raise HTTPException(status_code=404, detail="素材库不存在")
    return {"item": item}


@router.post("/api/assets/from-blob")
def create_asset_from_blob(body: FromBlobAssetCreate) -> dict[str, Any]:
    binfo = get_blob_info(body.blob_sha)
    if not binfo:
        raise HTTPException(status_code=404, detail="底层图片资源不存在")
    try:
        item = assets_svc.create_asset(
            library_id=body.library_id,
            title=body.title,
            kind="image",
            facet=body.facet,
            description=body.description,
            blob_info=binfo,
            categories=body.categories,
            tags=body.tags,
        )
    except KeyError:
        raise HTTPException(status_code=404, detail="素材库不存在")
    return {"item": item}


@router.patch("/api/assets/{asset_id}")
def patch_asset(asset_id: str, body: AssetPatch) -> dict[str, Any]:
    patch = {k: v for k, v in body.model_dump().items() if v is not None}
    item = assets_svc.update_asset(asset_id, patch)
    if not item:
        raise HTTPException(status_code=404, detail="素材不存在")
    return {"item": item}


@router.post("/api/assets/delete")
def soft_delete(body: AssetIdsBody) -> dict[str, Any]:
    return {"deleted": assets_svc.soft_delete_assets(body.ids)}


@router.post("/api/assets/restore")
def restore_assets(body: AssetIdsBody) -> dict[str, Any]:
    return {"restored": assets_svc.restore_assets(body.ids)}


@router.post("/api/assets/purge")
def purge_assets(body: AssetIdsBody) -> dict[str, Any]:
    return {"purged": assets_svc.purge_assets(body.ids)}
