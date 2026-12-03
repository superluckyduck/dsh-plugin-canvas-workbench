"""Bridge to the DeepSeek Harness LLM.

The canvas-workbench backend runs as a plain Python process; the model catalog
and the credentials live in DSH's Host process (`ctx.llm`). Host.js therefore
exposes a loopback POST route (`/canvas-workbench/llm`) guarded by a per-startup
token, and this module is the only place that talks to it.

Consequence: the plugin's text features (提示词润色 / 生图分析) use the same
models the user already configured in DSH, instead of borrowing a text model
from whichever image upstream happens to be selected.
"""

from __future__ import annotations

import json
import os
import threading
import time
from typing import Any

from providers import net

_HTTP_TIMEOUT = 60.0
_CHAT_TIMEOUT = 180.0

_lock = threading.Lock()
_cached: dict[str, Any] = {"at": 0.0, "value": None, "key": ""}


class DshLlmError(RuntimeError):
    """Raised when DSH's LLM cannot serve the request."""

    def __init__(self, message: str, *, code: str = "", status: int = 0, hint: str = ""):
        super().__init__(message)
        self.message = message
        self.code = code
        self.status = status
        self.hint = hint

    def detail(self) -> dict[str, Any]:
        return {
            "message": self.message,
            "hint": self.hint,
            "status": self.status,
            "code": self.code,
            "url": "",
            "model": "",
            "body": "",
        }


def _descriptor_path():
    from core import paths

    return paths.data_home() / "llm-bridge.json"


def _read_descriptor() -> tuple[str, str]:
    """Return (url, token) from the spawn env, else from the descriptor file."""
    url = (os.environ.get("DSH_CANVAS_WORKBENCH_LLM_URL") or "").strip()
    token = (os.environ.get("DSH_CANVAS_WORKBENCH_LLM_TOKEN") or "").strip()
    if url and token:
        return url, token

    path = _descriptor_path()
    try:
        key = f"{path}:{path.stat().st_mtime_ns}"
    except OSError:
        key = f"{path}:missing"
    with _lock:
        if _cached["key"] == key and _cached["value"] is not None:
            return _cached["value"]
    value = ("", "")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        value = (str(data.get("url") or "").strip(), str(data.get("token") or "").strip())
    except (OSError, ValueError):
        value = ("", "")
    with _lock:
        _cached["key"] = key
        _cached["value"] = value
        _cached["at"] = time.time()
    return value


def available() -> bool:
    url, token = _read_descriptor()
    return bool(url and token)


def _post(payload: dict[str, Any], *, timeout: float) -> dict[str, Any]:
    url, token = _read_descriptor()
    if not url or not token:
        raise DshLlmError(
            "DSH 模型通道尚未就绪，请重启 DSH 或点击面板右上角的「重启服务」后重试",
            code="NO_BRIDGE",
            hint="文案类能力由 DSH 自己的模型提供，需要宿主进程在线",
        )
    try:
        with net.client(timeout=timeout) as client:
            resp = client.post(url, json=payload, headers={"x-canvas-workbench-token": token})
    except Exception as exc:  # noqa: BLE001 - network layer reports everything this way
        raise DshLlmError(
            f"无法连接 DSH 模型通道：{exc}",
            code="BRIDGE_UNREACHABLE",
            hint="请确认 DSH 客户端仍在运行",
        ) from exc

    try:
        data = resp.json()
    except ValueError as exc:
        raise DshLlmError(
            f"DSH 模型通道返回了非 JSON 响应（HTTP {resp.status_code}）",
            code="BRIDGE_BAD_RESPONSE",
            status=resp.status_code,
        ) from exc

    if not isinstance(data, dict):
        raise DshLlmError("DSH 模型通道返回了意外的数据结构", code="BRIDGE_BAD_RESPONSE", status=resp.status_code)

    if resp.status_code >= 400 or not data.get("ok"):
        message = str(data.get("error") or f"DSH 模型调用失败（HTTP {resp.status_code}）")
        raise DshLlmError(
            message,
            code=str(data.get("code") or ""),
            status=int(data.get("upstreamStatus") or resp.status_code or 0),
            hint=str(data.get("hint") or ""),
        )
    return data


def models(*, timeout: float = _HTTP_TIMEOUT) -> dict[str, Any]:
    """List DSH providers/models plus the user's default selection."""
    data = _post({"op": "models"}, timeout=timeout)
    providers = []
    for row in data.get("providers") or []:
        if not isinstance(row, dict):
            continue
        items = []
        for m in row.get("models") or []:
            if isinstance(m, dict) and m.get("id"):
                items.append({"id": str(m["id"]), "name": str(m.get("name") or m["id"])})
        providers.append({"id": str(row.get("id") or ""), "name": str(row.get("name") or row.get("id") or ""), "models": items})
    default = data.get("default") or {}
    return {
        "providers": [p for p in providers if p["id"]],
        "default": {
            "provider": str(default.get("provider") or ""),
            "model": str(default.get("model") or ""),
        },
    }


def resolve(provider: str = "", model: str = "") -> tuple[str, str]:
    """Resolve the (provider, model) pair for a text call.

    Explicit arguments win, then the plugin settings, then DSH's default model.
    """
    from services import settings_svc

    chosen_provider = (provider or "").strip()
    chosen_model = (model or "").strip()
    if chosen_provider and chosen_model:
        return chosen_provider, chosen_model

    if not chosen_provider:
        chosen_provider = str(settings_svc.get_setting("dsh_provider", "") or "").strip()
    if not chosen_model:
        chosen_model = str(settings_svc.get_setting("dsh_model", "") or "").strip()
    if chosen_provider and chosen_model:
        return chosen_provider, chosen_model

    try:
        default = models().get("default") or {}
    except DshLlmError:
        default = {}
    if not chosen_provider:
        chosen_provider = str(default.get("provider") or "").strip()
    if not chosen_model:
        chosen_model = str(default.get("model") or "").strip()
    if not chosen_provider or not chosen_model:
        raise DshLlmError(
            "还没有选择 DSH 模型：请在「设置 → 全局生成参数」里选择用于文案的模型",
            code="NO_MODEL",
            hint="文案类能力使用 DSH 自己的模型，不再借用生图上游的文本模型",
        )
    return chosen_provider, chosen_model


def chat(
    messages: list[dict[str, Any]],
    *,
    system: str = "",
    provider: str = "",
    model: str = "",
    temperature: float | None = None,
    max_tokens: int | None = None,
    timeout: float = _CHAT_TIMEOUT,
) -> dict[str, Any]:
    """Run one non-streaming chat turn through DSH and return its text.

    Returns ``{"text", "provider", "model"}``; raises :class:`DshLlmError`.
    """
    chosen_provider, chosen_model = resolve(provider, model)
    payload: dict[str, Any] = {
        "op": "chat",
        "provider": chosen_provider,
        "model": chosen_model,
        "system": system or "",
        "messages": messages,
        "timeoutMs": int(max(5.0, timeout) * 1000),
    }
    if temperature is not None:
        payload["temperature"] = float(temperature)
    if max_tokens is not None:
        payload["maxTokens"] = int(max_tokens)

    data = _post(payload, timeout=timeout + 15.0)
    text = str(data.get("text") or "").strip()
    if not text:
        raise DshLlmError(
            "DSH 模型没有返回内容（可能是额度用尽或模型异常），原文案已保留",
            code="EMPTY",
            hint=str(data.get("warning") or ""),
        )
    return {
        "text": text,
        "provider": str(data.get("provider") or chosen_provider),
        "model": str(data.get("model") or chosen_model),
    }
