"""Append-only audit trail for destructive operations.

A library can hold thousands of imported assets, and one stray bulk delete is
hard to attribute after the fact. Every destructive call writes one JSON line so
"who removed these?" is answerable from the data home instead of guesswork.
"""
from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

from core.paths import data_home


def audit_log_path() -> Path:
    return data_home() / "audit.log"


def log(op: str, **fields: Any) -> None:
    """Best-effort append; auditing must never break the request itself."""
    row = {"ts": round(time.time(), 3), "op": op}
    row.update({k: v for k, v in fields.items() if v is not None})
    try:
        path = audit_log_path()
        with path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")
    except Exception:
        pass


def tail(limit: int = 100) -> list[dict[str, Any]]:
    path = audit_log_path()
    if not path.exists():
        return []
    try:
        lines = path.read_text(encoding="utf-8").splitlines()[-limit:]
    except Exception:
        return []
    out: list[dict[str, Any]] = []
    for line in lines:
        try:
            out.append(json.loads(line))
        except Exception:
            continue
    return out
