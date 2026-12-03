"""Shared HTTP client factory for upstream providers.

All outbound provider calls go through `client()` so a single switch controls
whether system proxy environment variables (HTTP_PROXY / NO_PROXY / ...) apply.
A malformed NO_PROXY such as `[::1]` makes httpx raise
`InvalidURL: Invalid port: ':1]'`, and corporate proxies commonly break
localhost relays, so the safe default is `trust_env=False`.
"""
from __future__ import annotations

import time
from typing import Any

import httpx

from services import settings_svc

_CACHE_TTL = 5.0
_cache: dict[str, Any] = {"at": 0.0, "trust_env": False}


def trust_env() -> bool:
    now = time.monotonic()
    if now - _cache["at"] > _CACHE_TTL:
        try:
            _cache["trust_env"] = bool(settings_svc.get_setting("use_system_proxy", False))
        except Exception:
            _cache["trust_env"] = False
        _cache["at"] = now
    return bool(_cache["trust_env"])


def invalidate() -> None:
    _cache["at"] = 0.0


def client(timeout: float = 60.0, follow_redirects: bool = True) -> httpx.Client:
    return httpx.Client(
        timeout=timeout,
        follow_redirects=follow_redirects,
        trust_env=trust_env(),
    )
