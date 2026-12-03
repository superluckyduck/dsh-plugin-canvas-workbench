"""Prompt templates CRUD, version history, and {{var}} rendering endpoints."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from services import prompts_svc

router = APIRouter(tags=["prompts"])


class PromptCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=160)
    body: str = ""
    kind: str = "image"
    category: str = ""
    tags: list[str] = Field(default_factory=list)
    scope: str = "global"


class PromptPatch(BaseModel):
    title: str | None = None
    body: str | None = None
    kind: str | None = None
    category: str | None = None
    tags: list[str] | None = None
    scope: str | None = None
    note: str | None = None


class PromptRenderReq(BaseModel):
    body: str
    variables: dict[str, Any] = Field(default_factory=dict)


@router.get("/api/prompts")
def list_prompts(kind: str = "", category: str = "", scope: str = "", q: str = "", limit: int = 100, offset: int = 0) -> dict[str, Any]:
    return prompts_svc.list_prompts(kind=kind, category=category, scope=scope, q=q, limit=limit, offset=offset)


@router.post("/api/prompts")
def create_prompt(body: PromptCreate) -> dict[str, Any]:
    return {"item": prompts_svc.create_prompt(body.model_dump())}


@router.get("/api/prompts/{prompt_id}")
def get_prompt(prompt_id: str) -> dict[str, Any]:
    item = prompts_svc.get_prompt(prompt_id)
    if not item:
        raise HTTPException(status_code=404, detail="模板不存在")
    return {"item": item}


@router.patch("/api/prompts/{prompt_id}")
def patch_prompt(prompt_id: str, body: PromptPatch) -> dict[str, Any]:
    patch = {k: v for k, v in body.model_dump().items() if v is not None}
    item = prompts_svc.update_prompt(prompt_id, patch)
    if not item:
        raise HTTPException(status_code=404, detail="模板不存在")
    return {"item": item}


@router.delete("/api/prompts/{prompt_id}")
def delete_prompt(prompt_id: str) -> dict[str, Any]:
    if not prompts_svc.delete_prompt(prompt_id):
        raise HTTPException(status_code=404, detail="模板不存在")
    return {"ok": True}


@router.get("/api/prompts/{prompt_id}/versions")
def prompt_versions(prompt_id: str) -> dict[str, Any]:
    return {"items": prompts_svc.list_versions(prompt_id)}


@router.post("/api/prompts/render")
def render_prompt(body: PromptRenderReq) -> dict[str, Any]:
    return {
        "rendered": prompts_svc.render_template(body.body, body.variables),
        "vars": prompts_svc.extract_vars(body.body),
    }
