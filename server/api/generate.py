"""Unified image generation, batch queue, AI prompt polish, and OpenAI /v1/* compatible endpoints."""
from __future__ import annotations

import base64
import time
from typing import Any

from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile
from pydantic import BaseModel, Field

from core.blobs import get_blob_bytes
from providers.registry import get_adapter
from services import analyst_svc, composer_svc, dsh_llm_svc, settings_svc, upstreams_svc
from services.jobs_svc import JOBS, error_detail

router = APIRouter(tags=["generate"])


def upstream_http_error(exc: Exception, *, status_code: int = 502) -> HTTPException:
    """Hand the raw upstream response to the client instead of one bare sentence.

    The detail is a dict so the UI can show the message first and the full body
    behind a disclosure; ``message`` stays at the top level for compatibility
    with callers that only read a string.
    """
    return HTTPException(status_code=status_code, detail=error_detail(exc))


def dsh_http_error(exc: Exception) -> HTTPException:
    """Map a DSH-LLM failure onto the same detail shape the UI already renders."""
    if isinstance(exc, dsh_llm_svc.DshLlmError):
        status = 400 if exc.code in {"NO_MODEL", "NO_BRIDGE", "EMPTY"} else 502
        return HTTPException(status_code=status, detail=exc.detail())
    return HTTPException(status_code=502, detail=error_detail(exc))


class GenerateReq(BaseModel):
    prompt: str = Field(..., min_length=1)
    upstream_id: str | None = None
    model: str = ""
    size: str = ""
    ratio: str = ""
    n: int = 1
    negative_prompt: str = ""
    transparent: bool = False
    source_page: str = "canvas"
    mode: str = ""
    blob_shas: list[str] = Field(default_factory=list)
    data_urls: list[str] = Field(default_factory=list)
    meta: dict[str, Any] = Field(default_factory=dict)


class BatchGenerateReq(BaseModel):
    source_page: str = "panel"
    items: list[dict[str, Any]] = Field(default_factory=list)


class PolishReq(BaseModel):
    prompt: str = Field(..., min_length=1)
    # 文案类能力走 DSH 自己的模型；这两个字段只是可选覆盖，默认取设置里的
    # dsh_provider / dsh_model，再退到 DSH 当前默认模型。
    provider: str = ""
    model: str = ""
    instruction: str = ""
    # Panel context: the copy is rewritten to fit the picture the user already
    # configured, so the text model needs the same style/layout/color the
    # composer will hand to the image model.
    title: str = ""
    style_id: str = ""
    layout_id: str = ""
    color_id: str = ""
    mode: str = ""
    ratio: str = ""
    extra: str = ""
    ref_count: int = 0


class AnalyseReq(BaseModel):
    messages: list[dict[str, str]] = Field(default_factory=list)
    provider: str = ""
    model: str = ""
    max_searches: int = 2


@router.post("/api/generate")
def generate_sync(body: GenerateReq) -> dict[str, Any]:
    try:
        return JOBS.execute_sync(**body.model_dump())
    except Exception as exc:
        raise upstream_http_error(exc)


@router.post("/api/generate/batch")
def generate_batch(body: BatchGenerateReq) -> dict[str, Any]:
    if not body.items:
        raise HTTPException(status_code=400, detail="批量任务不能为空")
    return JOBS.submit_batch(body.items, source_page=body.source_page)


@router.get("/api/jobs")
def list_jobs(batch_id: str = "") -> dict[str, Any]:
    return {"items": JOBS.list_jobs(batch_id=batch_id)}


@router.get("/api/jobs/{job_id}")
def get_job(job_id: str) -> dict[str, Any]:
    rec = JOBS.get_job(job_id)
    if not rec:
        raise HTTPException(status_code=404, detail="任务不存在")
    return {"job": rec}


@router.post("/api/jobs/{job_id}/cancel")
def cancel_job(job_id: str) -> dict[str, Any]:
    if not JOBS.cancel_job(job_id):
        raise HTTPException(status_code=404, detail="任务不存在")
    return {"ok": True}


@router.post("/api/polish")
def polish_prompt(body: PolishReq) -> dict[str, Any]:
    # 文案润色属于「文本能力」，统一走 DSH 自己的模型（ctx.llm），
    # 不再借用生图上游渠道里的文本模型。
    try:
        provider, model = dsh_llm_svc.resolve(body.provider, body.model)
    except dsh_llm_svc.DshLlmError as exc:
        raise dsh_http_error(exc) from exc

    # The user already chose a style, layout, palette and maybe reference images.
    # Rewriting the copy in a vacuum produces text that fights the picture, so the
    # selection is spelled out and the rewrite is asked to serve it.
    selection = composer_svc.describe_selection(
        style_id=body.style_id,
        layout_id=body.layout_id,
        color_id=body.color_id,
        mode=body.mode,
        ratio=body.ratio,
        extra=body.extra,
        ref_count=body.ref_count,
    )
    if body.instruction.strip():
        sys_msg = body.instruction.strip()
        if selection:
            sys_msg += "\n\n【这张图已确定的视觉设定】\n" + "\n".join(f"- {ln}" for ln in selection)
    elif selection:
        sys_msg = (
            "你是专业的商业视觉文案与 AI 绘图提示词专家。用户已经选好了这张图的画风、版式、配色，"
            "你要把用户的原始文案润色改写，让它真正适合这张将要生成的图，而不是泛泛地扩写。\n\n"
            "【这张图已确定的视觉设定】\n"
            + "\n".join(f"- {ln}" for ln in selection)
            + "\n\n要求：\n"
            "1. 语感与画风匹配：国风就写得有意境，漫画分镜就写得有动作感和对白节奏，"
            "写实摄影就走克制的高级感，潮流设计就短促有力。\n"
            "2. 篇幅与版式匹配：信息图/图文卡片要能排得下，控制在 3–5 个短句或要点；"
            "漫画分镜按格给短句，不要长段落。\n"
            "3. 用词与配色情绪一致，但不要在文案里写「蓝色」「高饱和」这类描述视觉的词，"
            "配色是给画师看的，不是给读者看的。\n"
            "4. 保留用户原有的信息点、数字、品牌名和专有名词，不要凭空添加事实。\n"
            "5. 有参考图时，文案要呼应参考图里真实存在的主体，不要写图中没有的东西。\n"
            "6. 直接输出润色后的文案正文，不要标题前缀、不要解释、不要用引号包裹。"
        )
    else:
        sys_msg = (
            "你是专业的 AI 绘图提示词专家。请将用户的画面描述润色扩写为一条细节丰富、构图清晰、"
            "光影材质明确的中文生图提示词，保持原意，直接输出最终提示词，不要加前缀或解释。"
        )
    try:
        result = dsh_llm_svc.chat(
            [{"role": "user", "content": body.prompt}],
            system=sys_msg,
            provider=provider,
            model=model,
        )
    except dsh_llm_svc.DshLlmError as exc:
        raise dsh_http_error(exc) from exc
    except Exception as exc:  # noqa: BLE001
        raise dsh_http_error(exc) from exc
    polished_text = str(result.get("text") or "").strip()
    if not polished_text:
        # Never hand back an empty rewrite: the panel writes this straight over the
        # user's copy, so a silent blank would look like the button deleted their text.
        raise HTTPException(status_code=502, detail="模型没有返回内容（可能是额度用尽或模型异常），原文案已保留")
    return {
        "polished": polished_text,
        "provider": result.get("provider") or provider,
        "model": result.get("model") or model,
        "used_selection": selection,
    }


@router.post("/api/panel/analyse")
def analyse_prompt(body: AnalyseReq) -> dict[str, Any]:
    """One turn of the conversational 分析 flow: ask back, search, or deliver a plan."""
    try:
        return analyst_svc.run_turn(
            body.messages,
            provider=body.provider,
            model=body.model,
            max_searches=max(0, min(body.max_searches, 3)),
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except dsh_llm_svc.DshLlmError as exc:
        raise dsh_http_error(exc) from exc
    except Exception as exc:
        raise dsh_http_error(exc) from exc


# ---- DSH text-model catalog ----

@router.get("/api/dsh/models")
def dsh_models() -> dict[str, Any]:
    """The DSH providers/models available for the plugin's text features.

    The settings UI renders these selectors, so 润色/分析 always run on a model
    the user actually configured in DSH — never on an image upstream's text model.
    """
    try:
        catalog = dsh_llm_svc.models()
    except dsh_llm_svc.DshLlmError as exc:
        raise dsh_http_error(exc) from exc
    settings = settings_svc.get_all_settings()
    return {
        "providers": catalog.get("providers") or [],
        "default": catalog.get("default") or {},
        "selected": {
            "provider": settings.get("dsh_provider") or "",
            "model": settings.get("dsh_model") or "",
        },
    }


# ---- OpenAI-compatible /v1/* endpoints ----

@router.get("/v1/models")
def v1_models(upstream_id: str = "") -> dict[str, Any]:
    ups = [upstreams_svc.get_upstream(upstream_id)] if upstream_id else upstreams_svc.list_upstreams(enabled_only=True)
    data: list[dict[str, Any]] = []
    seen: set[str] = set()
    now = int(time.time())
    for up in ups:
        if not up:
            continue
        models = up.get("models") or []
        if not models and up.get("default_image_model"):
            models = [{"id": up["default_image_model"], "kind": "image"}]
        for m in models:
            mid = m["id"] if isinstance(m, dict) else str(m)
            key = f"{up['id']}:{mid}"
            if key in seen:
                continue
            seen.add(key)
            data.append(
                {
                    "id": mid,
                    "object": "model",
                    "created": now,
                    "owned_by": up["name"],
                    "upstream_id": up["id"],
                    "kind": m.get("kind", "image") if isinstance(m, dict) else "image",
                }
            )
    return {"object": "list", "data": data}


@router.post("/v1/images/generations")
async def v1_images_generations(request: Request) -> dict[str, Any]:
    body = await request.json()
    prompt = str(body.get("prompt") or "").strip()
    if not prompt:
        raise HTTPException(status_code=400, detail="prompt 不能为空")
    try:
        res = JOBS.execute_sync(
            prompt=prompt,
            upstream_id=body.get("upstream_id") or None,
            model=str(body.get("model") or ""),
            size=str(body.get("size") or ""),
            ratio=str(body.get("ratio") or ""),
            n=int(body.get("n") or 1),
            transparent=body.get("background") == "transparent",
            source_page=str(body.get("source_page") or "v1"),
            mode="generate",
        )
    except Exception as exc:
        raise upstream_http_error(exc)

    want_url = body.get("response_format") == "url"
    out_data: list[dict[str, Any]] = []
    for o in res["outputs"]:
        sha = o["blob"]["sha256"]
        if want_url:
            out_data.append({"url": o["blob"]["url"], "sha256": sha, "history_id": o["history"]["id"]})
        else:
            raw = get_blob_bytes(sha)
            b64 = base64.b64encode(raw[0]).decode("ascii") if raw else ""
            out_data.append({"b64_json": b64, "url": o["blob"]["url"], "sha256": sha, "history_id": o["history"]["id"]})
    return {"created": int(time.time()), "data": out_data}


@router.post("/v1/images/edits")
async def v1_images_edits(
    request: Request,
    prompt: str = Form(""),
    model: str = Form(""),
    size: str = Form(""),
    n: int = Form(1),
    upstream_id: str = Form(""),
    source_page: str = Form("v1"),
    image: list[UploadFile] | None = File(default=None),
) -> dict[str, Any]:
    raw_images: list[tuple[bytes, str, str]] = []
    if image:
        for f in image:
            raw_images.append((await f.read(), f.content_type or "image/png", f.filename or "image.png"))
    else:
        form = await request.form()
        for k, v in form.multi_items():
            if k in ("image", "image[]") and hasattr(v, "read"):
                raw_images.append((await v.read(), getattr(v, "content_type", "") or "image/png", getattr(v, "filename", "") or "image.png"))
    if not prompt.strip():
        raise HTTPException(status_code=400, detail="prompt 不能为空")
    try:
        res = JOBS.execute_sync(
            prompt=prompt,
            upstream_id=upstream_id or None,
            model=model,
            size=size,
            n=n,
            source_page=source_page,
            mode="edit",
            raw_images=raw_images,
        )
    except Exception as exc:
        raise upstream_http_error(exc)

    out_data: list[dict[str, Any]] = []
    for o in res["outputs"]:
        sha = o["blob"]["sha256"]
        raw = get_blob_bytes(sha)
        b64 = base64.b64encode(raw[0]).decode("ascii") if raw else ""
        out_data.append({"b64_json": b64, "url": o["blob"]["url"], "sha256": sha, "history_id": o["history"]["id"]})
    return {"created": int(time.time()), "data": out_data}


@router.post("/v1/chat/completions")
async def v1_chat_completions(request: Request) -> dict[str, Any]:
    body = await request.json()
    messages = body.get("messages") or []
    up = upstreams_svc.resolve_upstream(body.get("upstream_id") or None, include_secret=True)
    if not up:
        raise HTTPException(status_code=400, detail="未配置可用上游")
    adapter = get_adapter(up)
    model = str(body.get("model") or up.get("default_text_model") or "")
    try:
        text = adapter.chat_completion(messages, model=model, temperature=float(body.get("temperature", 0.7)))
    except Exception as exc:
        raise upstream_http_error(exc)
    return {
        "id": f"chatcmpl-{int(time.time())}",
        "object": "chat.completion",
        "created": int(time.time()),
        "model": model,
        "choices": [{"index": 0, "message": {"role": "assistant", "content": text}, "finish_reason": "stop"}],
    }
