"""Canvas boards, Panel drafts, and Panel catalog/composer endpoints."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from services import boards_svc, catalog_images_svc, composer_svc

router = APIRouter(tags=["boards"])


class BoardSaveReq(BaseModel):
    id: str | None = None
    title: str = "未命名画布"
    content: dict[str, Any] = Field(default_factory=dict)
    thumb_blob_sha: str | None = None


class DraftSaveReq(BaseModel):
    id: str | None = None
    title: str = "未命名草稿"
    payload: dict[str, Any] = Field(default_factory=dict)


class ComposeReq(BaseModel):
    copy_text: str = ""
    title: str = ""
    style_id: str = ""
    layout_id: str = ""
    color_id: str = ""
    mode: str = "graphic-text"
    ratio: str = "3:4"
    extra_instructions: str = ""
    has_reference: bool = False


class SplitReq(BaseModel):
    text: str = ""
    max_cards: int = 12


@router.get("/api/boards")
def list_boards() -> dict[str, Any]:
    return {"items": boards_svc.list_boards()}


@router.get("/api/boards/{board_id}")
def get_board(board_id: str) -> dict[str, Any]:
    item = boards_svc.get_board(board_id)
    if not item:
        raise HTTPException(status_code=404, detail="画布存档不存在")
    return {"item": item}


@router.post("/api/boards")
def save_board(body: BoardSaveReq) -> dict[str, Any]:
    item = boards_svc.save_board(
        board_id=body.id,
        title=body.title,
        content=body.content,
        thumb_blob_sha=body.thumb_blob_sha,
    )
    return {"item": item}


@router.delete("/api/boards/{board_id}")
def delete_board(board_id: str) -> dict[str, Any]:
    if not boards_svc.delete_board(board_id):
        raise HTTPException(status_code=404, detail="画布存档不存在")
    return {"ok": True}


@router.get("/api/drafts")
def list_drafts() -> dict[str, Any]:
    return {"items": boards_svc.list_drafts()}


@router.get("/api/drafts/{draft_id}")
def get_draft(draft_id: str) -> dict[str, Any]:
    item = boards_svc.get_draft(draft_id)
    if not item:
        raise HTTPException(status_code=404, detail="草稿不存在")
    return {"item": item}


@router.post("/api/drafts")
def save_draft(body: DraftSaveReq) -> dict[str, Any]:
    item = boards_svc.save_draft(body.id, body.title, body.payload)
    return {"item": item}


@router.delete("/api/drafts/{draft_id}")
def delete_draft(draft_id: str) -> dict[str, Any]:
    if not boards_svc.delete_draft(draft_id):
        raise HTTPException(status_code=404, detail="草稿不存在")
    return {"ok": True}


def _with_images(kind: str, items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for item in items:
        row = dict(item)
        rel = catalog_images_svc.rel_of(item)
        if rel:
            row["img_rel"] = rel
            row["img_url"] = f"/api/catalog/img/{rel}"
        out.append(row)
    return out


@router.get("/api/catalog")
def get_catalog() -> dict[str, Any]:
    catalog = composer_svc.load_catalog()
    # Previews are downloaded lazily; kicking the refill here means the very
    # first time someone opens the picker the images start arriving.
    catalog_images_svc.ensure_background()
    return {kind: _with_images(kind, catalog.get(kind) or []) for kind in catalog_images_svc.KINDS}


@router.get("/api/catalog/samples")
def catalog_samples() -> dict[str, Any]:
    return catalog_images_svc.progress()


@router.post("/api/catalog/samples/sync")
def catalog_samples_sync() -> dict[str, Any]:
    catalog_images_svc.ensure_background()
    return catalog_images_svc.progress()


@router.get("/api/catalog/img/{rel:path}")
def catalog_image(rel: str) -> FileResponse:
    found = catalog_images_svc.resolve(rel)
    if found is None:
        raise HTTPException(status_code=404, detail="样例图尚未下载")
    return FileResponse(
        found,
        headers={"Cache-Control": "public, max-age=604800"},
    )


@router.post("/api/panel/compose")
def compose_prompt(body: ComposeReq) -> dict[str, Any]:
    return {"prompt": composer_svc.compose_panel_prompt(**body.model_dump())}


@router.post("/api/panel/split")
def split_copy(body: SplitReq) -> dict[str, Any]:
    return {"cards": composer_svc.split_copy_into_cards(body.text, max_cards=body.max_cards)}
