"""Provider adapter registry."""
from __future__ import annotations

from typing import Any

from providers.base import ADAPTER_SCHEMAS, BaseAdapter
from providers.dashscope import DashScopeAdapter
from providers.lupi_async import LupiAsyncAdapter
from providers.minimax import MiniMaxAdapter
from providers.openai_compat import OpenAICompatAdapter
from providers.relay_pool import RelayPoolAdapter

_REGISTRY: dict[str, type[BaseAdapter]] = {
    "openai": OpenAICompatAdapter,
    "lupi": LupiAsyncAdapter,
    "dashscope": DashScopeAdapter,
    "minimax": MiniMaxAdapter,
    "relay_pool": RelayPoolAdapter,
}


def list_adapter_types() -> list[dict[str, Any]]:
    return ADAPTER_SCHEMAS


def get_adapter(upstream: dict[str, Any]) -> BaseAdapter:
    atype = str(upstream.get("adapter_type") or "openai").strip().lower()
    cls = _REGISTRY.get(atype) or OpenAICompatAdapter
    return cls(upstream)
