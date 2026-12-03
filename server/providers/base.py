"""Base abstractions and schemas for pluggable upstream providers."""
from __future__ import annotations

import base64
import html
import io
import json
import re
from dataclasses import dataclass, field
from typing import Any

import httpx

RATIO_TO_SIZE = {
    "1:1": "1024x1024",
    "2:3": "1024x1536",
    "3:4": "1024x1536",
    "9:16": "1024x1536",
    "3:2": "1536x1024",
    "4:3": "1536x1024",
    "16:9": "1536x1024",
    "2.35:1": "1536x1024",
}

SIZE_TO_RATIO = {
    "1024x1024": "1:1",
    "1024x1536": "2:3",
    "1536x1024": "3:2",
    "1024x1792": "9:16",
    "1792x1024": "16:9",
    "1280x720": "16:9",
    "720x1280": "9:16",
}

ADAPTER_SCHEMAS: list[dict[str, Any]] = [
    {
        "type": "openai",
        "label": "OpenAI 兼容接口",
        "description": "标准 /v1/images/generations、/v1/images/edits 与 /v1/chat/completions（适用于各类中转、OneAPI、NewAPI、Seedream 等）",
        "default_base_url": "https://api.openai.com/v1",
        "default_image_model": "gpt-image-1",
        "default_text_model": "gpt-4o-mini",
        "needs_api_key": True,
        "extra_fields": [
            {
                "key": "edits_style",
                "label": "图生图协议",
                "kind": "select",
                "default": "auto",
                "options": [
                    {"value": "auto", "label": "自动（multipart 优先，失败回退 JSON）"},
                    {"value": "multipart", "label": "仅 multipart/form-data"},
                    {"value": "json", "label": "仅 JSON（image_url / images）"},
                ],
            },
            {
                "key": "timeout_sec",
                "label": "超时秒数",
                "kind": "number",
                "default": 240,
            },
        ],
    },
    {
        "type": "lupi",
        "label": "LUPI 异步接口",
        "description": "支持 Idempotency-Key 与 202 任务轮询的 OpenAI 风格生图上游（如 lupi.mlgb7.com）",
        "default_base_url": "https://lupi.mlgb7.com/v1",
        "default_image_model": "gpt-image-2",
        "default_text_model": "",
        "needs_api_key": True,
        "extra_fields": [
            {"key": "poll_interval_sec", "label": "轮询间隔（秒）", "kind": "number", "default": 3},
            {"key": "timeout_sec", "label": "最长等待（秒）", "kind": "number", "default": 300},
        ],
    },
    {
        "type": "dashscope",
        "label": "阿里云 DashScope",
        "description": "原生 DashScope 图像生成接口（qwen-image / wanx 等）",
        "default_base_url": "https://dashscope.aliyuncs.com/api/v1",
        "default_image_model": "qwen-image",
        "default_text_model": "qwen-plus",
        "needs_api_key": True,
        "extra_fields": [
            {"key": "timeout_sec", "label": "超时秒数", "kind": "number", "default": 240},
        ],
    },
    {
        "type": "minimax",
        "label": "MiniMax 原生图像",
        "description": "MiniMax /image_generation 接口（image-01，支持主体参考）",
        "default_base_url": "https://api.minimaxi.com/v1",
        "default_image_model": "image-01",
        "default_text_model": "",
        "needs_api_key": True,
        "extra_fields": [
            {"key": "timeout_sec", "label": "超时秒数", "kind": "number", "default": 180},
        ],
    },
    {
        "type": "relay_pool",
        "label": "本地号池反代",
        "description": "本机或局域网 OpenAI 兼容中转/号池服务（默认 127.0.0.1:38651）",
        "default_base_url": "http://127.0.0.1:38651/v1",
        "default_image_model": "gpt-image-1",
        "default_text_model": "gpt-4o-mini",
        "needs_api_key": False,
        "extra_fields": [
            {"key": "timeout_sec", "label": "超时秒数", "kind": "number", "default": 240},
        ],
    },
]


@dataclass
class ImageInput:
    data: bytes
    mime: str = "image/png"
    filename: str = "ref.png"

    def as_data_url(self) -> str:
        b64 = base64.b64encode(self.data).decode("ascii")
        return f"data:{self.mime};base64,{b64}"


@dataclass
class GenerateRequest:
    prompt: str
    model: str = ""
    size: str = "1024x1024"
    ratio: str = ""
    n: int = 1
    negative_prompt: str = ""
    transparent: bool = False
    images: list[ImageInput] = field(default_factory=list)
    extra: dict[str, Any] = field(default_factory=dict)


@dataclass
class GenerateResult:
    images: list[tuple[bytes, str]]  # (bytes, mime)
    model_used: str
    revised_prompt: str = ""
    raw_meta: dict[str, Any] = field(default_factory=dict)


def normalize_api_root(base_url: str) -> str:
    url = (base_url or "").strip().rstrip("/")
    if not url:
        return ""
    if not url.startswith(("http://", "https://")):
        url = "https://" + url
    return url


def classify_model_id(mid: str) -> str:
    low = (mid or "").lower()
    image_hints = (
        "image", "dall-e", "dalle", "flux", "sdxl", "sd3", "midjourney", "mj",
        "imagen", "seedream", "kolors", "wanx", "qwen-image", "cogview",
        "glm-image", "ideogram", "recraft", "grok-2-image", "grok-imagine",
        "nanobanana", "nano-banana", "sensenova", "kling", "jimeng",
    )
    if any(h in low for h in image_hints):
        return "image"
    if any(h in low for h in ("embedding", "rerank", "tts", "whisper", "audio", "moderation")):
        return "other"
    return "text"


class UpstreamError(RuntimeError):
    """Upstream failure that keeps the raw response so the caller can pass it on.

    Gateways fail in many shapes: HTTP 4xx/5xx, HTML error pages, or HTTP 200
    carrying an error object / empty ``data``. Collapsing all of that into a
    short sentence leaves the user guessing, so the status, body and endpoint
    travel with the exception.
    """

    def __init__(
        self,
        message: str,
        *,
        status: int = 0,
        body: str = "",
        url: str = "",
        model: str = "",
        hint: str = "",
    ):
        super().__init__(message)
        self.message = message
        self.status = status
        self.body = body
        self.url = url
        self.model = model
        self.hint = hint

    def detail(self) -> dict[str, Any]:
        return {
            "message": self.message,
            "hint": self.hint,
            "status": self.status,
            "url": self.url,
            "model": self.model,
            "body": self.body,
        }


def _trim_for_display(obj: Any, depth: int = 0) -> Any:
    """Shrink a payload for display: keep structure, drop megabyte base64."""
    if depth > 6:
        return "…"
    if isinstance(obj, str):
        if len(obj) <= 200:
            return obj
        head = obj[:120].replace("\n", " ")
        return f"{head}… <{len(obj)} 字符>"
    if isinstance(obj, list):
        if len(obj) > 12:
            return [_trim_for_display(x, depth + 1) for x in obj[:12]] + [f"… 共 {len(obj)} 项"]
        return [_trim_for_display(x, depth + 1) for x in obj]
    if isinstance(obj, dict):
        return {str(k): _trim_for_display(v, depth + 1) for k, v in list(obj.items())[:40]}
    return obj


def summarize_upstream_payload(payload: Any, *, max_chars: int = 4000) -> str:
    """Render an upstream JSON payload as compact text with long blobs elided."""
    try:
        text = json.dumps(_trim_for_display(payload), ensure_ascii=False, indent=1)
    except Exception:
        text = str(payload)
    return text[:max_chars]


def summarize_upstream_text(text: str, *, max_chars: int = 4000) -> str:
    """Summarize a raw response body, parsing JSON when possible."""
    raw = (text or "").strip()
    if not raw:
        return ""
    if raw[0] in "{[":
        try:
            return summarize_upstream_payload(json.loads(raw), max_chars=max_chars)
        except Exception:
            pass
    if raw[0] == "<" and "<html" in raw[:2000].lower():
        # Cloudflare / nginx error pages are unreadable as source; keep the title
        # and the visible text so the card shows "524: A timeout occurred".
        title = ""
        m = re.search(r"<title[^>]*>(.*?)</title>", raw, re.I | re.S)
        if m:
            title = " ".join(m.group(1).split())
        body = re.sub(r"(?is)<(script|style|head)\b.*?</\1>", " ", raw)
        body = re.sub(r"(?s)<[^>]+>", " ", body)
        body = " ".join(html.unescape(body).split())
        # The <h1> usually repeats the tail of <title> ("site | 524: ..."), so
        # drop that leading repeat instead of printing the same line twice.
        for seg in reversed([s.strip() for s in title.split("|") if s.strip()]):
            if body.startswith(seg):
                body = body[len(seg):].strip()
                break
        parts = [p for p in (title, body) if p]
        return ("\n".join(parts) or raw)[:max_chars]
    return raw[:max_chars]


def upstream_error_hint(payload: Any) -> str:
    """Pull a human-readable reason out of an HTTP-200 error envelope."""
    if not isinstance(payload, dict):
        return ""
    err = payload.get("error")
    if isinstance(err, dict):
        msg = err.get("message") or err.get("msg") or err.get("detail") or err.get("code")
        if msg:
            return str(msg)
    elif isinstance(err, str) and err.strip():
        return err.strip()
    for key in ("message", "msg", "detail", "reason", "error_message"):
        val = payload.get(key)
        if isinstance(val, str) and val.strip():
            return val.strip()
    diag = payload.get("diagnosis")
    if isinstance(diag, dict):
        for key in ("summary", "label", "code", "message"):
            val = diag.get(key)
            if isinstance(val, str) and val.strip():
                return val.strip()
    return ""


def describe_empty_payload(payload: Any) -> str:
    """Explain why a successful-looking response carried no image."""
    if not isinstance(payload, dict):
        return "上游返回的内容不是 JSON 对象"
    hint = upstream_error_hint(payload)
    # `payload.get("data") or ...` would treat an empty list as absent, so probe
    # the keys explicitly: "data 是空数组" and "没有 data 字段" are different bugs.
    key = next((k for k in ("data", "results", "images") if k in payload), "")
    items = payload.get(key) if key else None
    if isinstance(items, list) and not items:
        reason = f"{key} 是空数组"
    elif items is None:
        keys = "、".join(list(payload.keys())[:8]) or "无字段"
        reason = f"响应里没有 data/results/images（现有字段：{keys}）"
    else:
        reason = "data 里没有可识别的图像字段（b64_json / url）"
    task_id = payload.get("task_id") or payload.get("id")
    if task_id and str(payload.get("status") or "").lower() in ("queued", "running", "pending", "processing"):
        reason = f"上游返回的是异步任务（task_id={task_id}，status={payload.get('status')}），但该渠道未取到任务结果"
    return f"{hint}（{reason}）" if hint else reason


def compact_excerpt(text: str, max_chars: int = 300) -> str:
    """One-line, length-capped view of a body for use inside an error message."""
    flat = " ".join((text or "").split())
    return flat[:max_chars] + ("…" if len(flat) > max_chars else "")


def status_hint(status: int) -> str:
    """Actionable advice for the status codes users can actually fix."""
    if status in (401, 403):
        return "API Key 无效或没有该模型的权限，请到「⚙ 上游与设置」检查密钥与权限"
    if status == 402:
        return "上游账户额度不足，请充值或换一个渠道"
    if status == 404:
        return "接口或模型不存在，请检查 Base URL 是否带 /v1 以及模型名是否在上游模型列表里"
    if status == 429:
        return "上游限流或并发已满，稍等片刻再试，或降低批量张数"
    if status in (502, 503, 504):
        return "上游网关/中转暂时不可用，稍后重试或换一个渠道"
    if status == 524:
        return "上游网关等待超时（通常是图生图太慢），可减少张数或改用更快的模型"
    if status >= 500:
        return "上游服务端异常，稍后重试"
    return ""


def raise_for_upstream_status(
    resp: httpx.Response,
    *,
    label: str,
    url: str = "",
    model: str = "",
) -> None:
    """Raise UpstreamError carrying the full body for any HTTP >= 400."""
    if resp.status_code < 400:
        return
    body = summarize_upstream_text(resp.text)
    excerpt = compact_excerpt(body)
    upstream_hint = upstream_error_hint(_safe_json(resp.text))
    # Some gateways report exhausted credit as 429, so let the wording win.
    quota_words = ("quota", "insufficient", "balance", "credit", "billing", "额度", "余额")
    if any(w in upstream_hint.lower() for w in quota_words):
        advice = status_hint(402)
    else:
        advice = status_hint(resp.status_code)
    # Prefer the actionable advice, but keep the gateway's own words when they
    # say something different (e.g. 429 "insufficient_quota" vs "rate limited").
    hint = advice
    if upstream_hint and upstream_hint.lower() not in advice.lower():
        hint = f"{upstream_hint}｜{advice}" if advice else upstream_hint
    raise UpstreamError(
        f"{label} ({resp.status_code}): {excerpt}" if excerpt else f"{label} ({resp.status_code})",
        status=resp.status_code,
        body=body,
        url=url,
        model=model,
        hint=hint,
    )


def _safe_json(text: str) -> Any:
    raw = (text or "").strip()
    if raw[:1] not in ("{", "["):
        return None
    try:
        return json.loads(raw)
    except Exception:
        return None


def read_json_response(
    resp: httpx.Response,
    *,
    label: str,
    url: str = "",
    model: str = "",
) -> dict[str, Any]:
    """Parse a 2xx response, surfacing the raw body when it is not JSON."""
    try:
        data = resp.json()
    except Exception:
        raise UpstreamError(
            f"{label} 返回的不是 JSON",
            status=resp.status_code,
            body=summarize_upstream_text(resp.text),
            url=url,
            model=model,
        ) from None
    if not isinstance(data, dict):
        raise UpstreamError(
            f"{label} 返回了意外的 JSON 结构",
            status=resp.status_code,
            body=summarize_upstream_payload(data),
            url=url,
            model=model,
        )
    return data


def extract_images_from_openai_json(payload: dict[str, Any], client: httpx.Client) -> list[tuple[bytes, str]]:
    """Extract (bytes, mime) from standard OpenAI /v1/images/* JSON responses."""
    out: list[tuple[bytes, str]] = []
    if not isinstance(payload, dict):
        return out
    items = payload.get("data") or payload.get("results") or payload.get("images") or []
    if isinstance(items, dict):
        items = [items]
    for item in items:
        if isinstance(item, str):
            if item.startswith(("http://", "https://")):
                r = client.get(item, timeout=60.0)
                r.raise_for_status()
                ct = (r.headers.get("content-type") or "image/png").split(";")[0].strip()
                out.append((r.content, ct))
            else:
                raw = item.split(",", 1)[1] if "," in item else item
                out.append((base64.b64decode(raw), "image/png"))
            continue
        if not isinstance(item, dict):
            continue
        b64 = item.get("b64_json") or item.get("base64") or item.get("image_base64")
        if b64:
            raw = b64.split(",", 1)[1] if "," in b64 else b64
            out.append((base64.b64decode(raw), "image/png"))
            continue
        url = item.get("url") or item.get("image_url")
        if isinstance(url, dict):
            url = url.get("url")
        if url:
            if str(url).startswith("data:"):
                head, b64s = str(url).split(",", 1)
                mime = head.split(";")[0].replace("data:", "") or "image/png"
                out.append((base64.b64decode(b64s), mime))
            else:
                r = client.get(str(url), timeout=60.0)
                r.raise_for_status()
                ct = (r.headers.get("content-type") or "image/png").split(";")[0].strip()
                out.append((r.content, ct))
    return out


class BaseAdapter:
    adapter_type: str = "openai"

    def __init__(self, upstream: dict[str, Any]):
        self.upstream = upstream
        self.base_url = normalize_api_root(upstream.get("base_url") or "")
        self.api_key = (upstream.get("api_key") or "").strip()
        self.default_image_model = (upstream.get("default_image_model") or "").strip()
        self.default_text_model = (upstream.get("default_text_model") or "").strip()
        self.config = upstream.get("config") or {}

    def timeout(self) -> float:
        try:
            return max(15.0, float(self.config.get("timeout_sec") or 240))
        except Exception:
            return 240.0

    def headers(self) -> dict[str, str]:
        h: dict[str, str] = {}
        if self.api_key:
            h["Authorization"] = f"Bearer {self.api_key}"
        return h

    def list_models(self) -> list[dict[str, Any]]:
        raise NotImplementedError

    def test_connection(self) -> dict[str, Any]:
        models = self.list_models()
        return {"ok": True, "models_count": len(models), "models": models}

    def generate_image(self, req: GenerateRequest) -> GenerateResult:
        raise NotImplementedError

    def chat_completion(self, messages: list[dict[str, Any]], model: str = "", temperature: float = 0.7) -> str:
        raise NotImplementedError
