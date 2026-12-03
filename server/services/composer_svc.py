"""Panel mode catalog loader & structured prompt composer."""
from __future__ import annotations

import json
import re
from functools import lru_cache
from typing import Any

from core.paths import catalog_path


@lru_cache(maxsize=1)
def load_catalog() -> dict[str, Any]:
    p = catalog_path()
    if not p.exists():
        return {"styles": [], "layouts": [], "colors": []}
    try:
        return json.loads(p.read_text("utf-8"))
    except Exception:
        return {"styles": [], "layouts": [], "colors": []}


def find_catalog_item(kind: str, item_id: str) -> dict[str, Any] | None:
    if not item_id:
        return None
    cat = load_catalog()
    for it in cat.get(kind, []):
        if it.get("id") == item_id:
            return it
    return None


def compose_panel_prompt(
    *,
    copy_text: str,
    title: str = "",
    style_id: str = "",
    layout_id: str = "",
    color_id: str = "",
    mode: str = "graphic-text",
    ratio: str = "3:4",
    extra_instructions: str = "",
    has_reference: bool = False,
) -> str:
    """Compose a clean, high-craft image generation prompt for Panel mode."""
    parts: list[str] = []
    style = find_catalog_item("styles", style_id)
    layout = find_catalog_item("layouts", layout_id)
    color = find_catalog_item("colors", color_id)

    if mode == "photo":
        parts.append("【画面定位】高质量摄影/场景插图，无多余文字水印，突出主体叙事与光影层次。")
    else:
        parts.append("【画面定位】视觉信息图/图文卡片，排版清晰、层次分明、中文文字准确工整。")

    if title.strip():
        parts.append(f"【主题标题】{title.strip()}")
    if copy_text.strip():
        parts.append(f"【核心内容】{copy_text.strip()}")
    if style:
        desc = style.get("features") or style.get("name_en") or style.get("id")
        parts.append(f"【视觉风格】{style.get('name_en', '')}（{style.get('group_name', '')}）：{desc}")
    if layout:
        parts.append(f"【版式构图】{layout.get('title', '')}：{layout.get('prompt', '')}")
    if color:
        parts.append(f"【色彩基调】{color.get('name', '')}：{color.get('prompt', '')}")
    if ratio:
        parts.append(f"【画幅比例】{ratio}")
    if has_reference:
        parts.append("【参考融合】充分参考所提供的参考图片中的主体特征、服装或视觉风格，保持自然一致。")
    if extra_instructions.strip():
        parts.append(f"【补充要求】{extra_instructions.strip()}")
    return "\n".join(parts)


_MODE_LABELS = {"graphic-text": "图文卡片", "photo": "摄影 / 插画"}


def describe_selection(
    *,
    style_id: str = "",
    layout_id: str = "",
    color_id: str = "",
    mode: str = "",
    ratio: str = "",
    extra: str = "",
    ref_count: int = 0,
) -> list[str]:
    """Describe the panel's current visual selection as readable lines.

    The polish endpoint feeds these lines to the text model so the rewritten copy
    fits the picture that will actually be generated (style voice, layout capacity,
    palette mood, reference subjects) instead of being a generic rewrite that
    ignores everything the user already picked.
    """
    lines: list[str] = []
    if mode:
        lines.append(f"画法：{_MODE_LABELS.get(mode, mode)}")
    style = find_catalog_item("styles", style_id)
    if style:
        label = style.get("name_en") or style.get("id", "")
        group = style.get("group_name") or ""
        head = f"画风：{label}（{group}）" if group else f"画风：{label}"
        desc = (style.get("features") or "").strip()
        lines.append(f"{head}—— {desc}" if desc else head)
    layout = find_catalog_item("layouts", layout_id)
    if layout:
        lines.append(f"版式：{layout.get('title', '')}—— {layout.get('prompt', '')}")
    color = find_catalog_item("colors", color_id)
    if color:
        lines.append(f"配色：{color.get('name', '')}—— {color.get('prompt', '')}")
    if ratio:
        lines.append(f"画幅：{ratio}")
    if ref_count > 0:
        lines.append(f"参考图：{ref_count} 张（文案要与参考图的主体和氛围呼应，不要写出图中没有的东西）")
    if extra.strip():
        lines.append(f"补充要求：{extra.strip()}")
    return lines


def split_copy_into_cards(text: str, max_cards: int = 12) -> list[dict[str, str]]:
    """Split long article/script copy into card items by blank lines or numbered headings."""
    raw = (text or "").strip()
    if not raw:
        return []
    blocks = [b.strip() for b in re.split(r"\n\s*\n+", raw) if b.strip()]
    if len(blocks) == 1:
        # Try splitting by markdown headings or numbered lines
        lines = [ln.strip() for ln in raw.splitlines() if ln.strip()]
        if len(lines) > 1:
            blocks = lines
    cards: list[dict[str, str]] = []
    for idx, blk in enumerate(blocks[:max_cards], start=1):
        first_line = blk.splitlines()[0].lstrip("#•-*0123456789.、) ").strip()
        title = first_line[:24] if first_line else f"分镜 {idx}"
        cards.append({"title": title, "copy": blk})
    return cards
