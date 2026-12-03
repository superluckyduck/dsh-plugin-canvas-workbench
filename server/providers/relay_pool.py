"""Local relay pool adapter (OpenAI-compatible local proxy)."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from providers.openai_compat import OpenAICompatAdapter


def _probe_local_relay_key() -> str:
    """Optionally discover a user key created by a local relay service.

    The relay keeps its own keys in an encrypted sqlite (``data/accounts.db`` ->
    ``auth_keys.key_hash``) and mirrors them to ``user-api-keys.json`` as
    ``{"keys": [...]}``. Older builds wrote a bare list / dict here, so all three
    shapes are accepted. Values are plaintext raw keys (``sk-...``); entries that
    look like a hash are skipped instead of being sent upstream as a Key.
    """
    cand = Path.home() / ".dsh" / "chatgpt2api-image" / "user-api-keys.json"
    if not cand.exists():
        return ""
    try:
        data = json.loads(cand.read_text("utf-8"))
        if isinstance(data, dict) and isinstance(data.get("keys"), list):
            data = data["keys"]
        if isinstance(data, list) and data:
            first = data[0]
            if isinstance(first, dict):
                return _as_raw_key(first.get("key") or first.get("api_key") or "")
            return _as_raw_key(first)
        if isinstance(data, dict):
            return _as_raw_key(data.get("key") or data.get("api_key") or "")
    except Exception:
        pass
    return ""


def _as_raw_key(value: Any) -> str:
    """Accept a plaintext ``sk-...`` key; refuse anything that is not shaped like one."""
    key = str(value or "").strip()
    if not key.startswith("sk-"):
        # The relay stores sha256 hashes of keys in accounts.db; a 64-char hex string
        # would never authenticate, so treat it as "no key found" instead.
        return ""
    return key


class RelayPoolAdapter(OpenAICompatAdapter):
    adapter_type = "relay_pool"

    def __init__(self, upstream: dict[str, Any]):
        super().__init__(upstream)
        if not self.base_url:
            self.base_url = "http://127.0.0.1:38651/v1"
        if not self.api_key:
            self.api_key = _probe_local_relay_key()
