"""Unified Prompt Templates service with {{var|default}} rendering and versioning."""
from __future__ import annotations

import json
import re
import uuid
from typing import Any

from core.db import connect, now_ts, transaction

_VAR_RE = re.compile(r"\{\{\s*([a-zA-Z0-9_\u4e00-\u9fff.-]+)(?:\|([^}]*))?\s*\}\}")

BUILTIN_PROMPTS: list[dict[str, Any]] = [
    {
        "id": "builtin_portrait",
        "title": "人物肖像 · 写实棚拍",
        "kind": "image",
        "category": "人物",
        "tags": ["人物", "写实", "棚拍"],
        "scope": "global",
        "body": "{{主体|一位气质优雅的年轻女性}}，身穿{{服装|简约米色羊绒针织衫}}，{{姿势|自然侧身回眸微笑}}，{{光线|柔和窗光与细腻补光}}，{{背景|干净暖灰色极简摄影棚}}，85mm 镜头浅景深，高质感电影皮肤细节。",
    },
    {
        "id": "builtin_outfit",
        "title": "服装展示 · 时尚大片",
        "kind": "image",
        "category": "服装",
        "tags": ["服装", "时尚", "电商"],
        "scope": "global",
        "body": "全身时尚杂志棚拍，模特穿着{{服装描述|剪裁利落的浅驼色风衣与高腰长裤}}，{{风格|都市高级感}}，{{光线|柔和柔光箱主光+轮廓光}}，面料纹理清晰、褶皱自然、色彩还原真实，干净浅灰背景。",
    },
    {
        "id": "builtin_local_edit",
        "title": "局部编辑 · 保持原图一致",
        "kind": "edit",
        "category": "局部编辑",
        "tags": ["局部编辑", "重绘"],
        "scope": "editor",
        "body": "仅修改图中标注选区内的对象：将选中区域替换为{{目标内容|一件法式奶油白丝绸衬衫}}。严格保持选区以外的人物面容、姿态、光照方向、透视关系与背景像素完全一致，边缘自然融合无痕迹。",
    },
    {
        "id": "builtin_polish",
        "title": "提示词润色 · 通用扩写",
        "kind": "polish",
        "category": "润色",
        "tags": ["润色", "系统"],
        "scope": "global",
        "body": "请把下面的画面草稿改写为一条适合 AI 图像生成的精炼中文提示词，补充构图、镜头景别、材质质感、光线与氛围，不要改变原意，不要输出多余解释：\n\n{{原始描述}}",
    },
    {
        "id": "builtin_negative",
        "title": "通用负面提示词",
        "kind": "negative",
        "category": "负面",
        "tags": ["负面", "质量控制"],
        "scope": "global",
        "body": "低清晰度，模糊，变形手指，多余肢体，扭曲五官，水印，乱码文字，过曝，塑料感，廉价滤镜，画面裁切残缺",
    },
]


def extract_vars(body: str) -> list[dict[str, Any]]:
    seen: dict[str, dict[str, Any]] = {}
    for m in _VAR_RE.finditer(body or ""):
        name = m.group(1).strip()
        default = m.group(2)
        if name not in seen:
            seen[name] = {
                "name": name,
                "default": default.strip() if default is not None else "",
                "required": default is None,
            }
    return list(seen.values())


def render_template(body: str, variables: dict[str, Any] | None = None) -> str:
    vals = variables or {}

    def _repl(m: re.Match[str]) -> str:
        name = m.group(1).strip()
        default = m.group(2)
        if name in vals and str(vals[name]).strip() != "":
            return str(vals[name])
        if default is not None:
            return default
        return m.group(0)

    return _VAR_RE.sub(_repl, body or "")


def seed_builtin_prompts() -> None:
    ts = now_ts()
    with transaction() as con:
        for item in BUILTIN_PROMPTS:
            exists = con.execute("SELECT 1 FROM prompts WHERE id = ?", (item["id"],)).fetchone()
            if exists:
                continue
            v = extract_vars(item["body"])
            con.execute(
                """
                INSERT INTO prompts(
                    id, title, body, kind, category, tags_json, vars_json,
                    scope, builtin, version, deleted_at, created_at, updated_at
                ) VALUES(?, ?, ?, ?, ?, ?, ?, ?, 1, 1, NULL, ?, ?)
                """,
                (
                    item["id"], item["title"], item["body"], item["kind"], item["category"],
                    json.dumps(item["tags"], ensure_ascii=False),
                    json.dumps(v, ensure_ascii=False),
                    item["scope"], ts, ts,
                ),
            )
            con.execute(
                "INSERT INTO prompt_versions(id, prompt_id, version, title, body, note, created_at) VALUES(?, ?, 1, ?, ?, ?, ?)",
                (f"pv_{uuid.uuid4().hex[:10]}", item["id"], item["title"], item["body"], "内置初始版本", ts),
            )


def _row_to_dict(row: Any) -> dict[str, Any]:
    d = dict(row)
    try:
        d["tags"] = json.loads(d.pop("tags_json", "[]") or "[]")
    except Exception:
        d["tags"] = []
    try:
        d["vars"] = json.loads(d.pop("vars_json", "[]") or "[]")
    except Exception:
        d["vars"] = []
    d["builtin"] = bool(d.get("builtin"))
    return d


def list_prompts(
    *,
    kind: str = "",
    category: str = "",
    scope: str = "",
    q: str = "",
    limit: int = 100,
    offset: int = 0,
) -> dict[str, Any]:
    seed_builtin_prompts()
    where = ["deleted_at IS NULL"]
    params: list[Any] = []
    if kind:
        where.append("kind = ?")
        params.append(kind)
    if category:
        where.append("category = ?")
        params.append(category)
    if scope:
        where.append("(scope = ? OR scope = 'global')")
        params.append(scope)
    if q.strip():
        like = f"%{q.strip()}%"
        where.append("(title LIKE ? OR body LIKE ? OR category LIKE ? OR tags_json LIKE ?)")
        params.extend([like, like, like, like])
    wsql = " WHERE " + " AND ".join(where)
    limit = max(1, min(300, int(limit or 100)))
    offset = max(0, int(offset or 0))

    con = connect()
    try:
        total = con.execute(f"SELECT COUNT(*) FROM prompts{wsql}", params).fetchone()[0]
        rows = con.execute(
            f"SELECT * FROM prompts{wsql} ORDER BY builtin DESC, updated_at DESC LIMIT ? OFFSET ?",
            [*params, limit, offset],
        ).fetchall()
    finally:
        con.close()
    return {"total": total, "limit": limit, "offset": offset, "items": [_row_to_dict(r) for r in rows]}


def get_prompt(prompt_id: str) -> dict[str, Any] | None:
    con = connect()
    try:
        row = con.execute("SELECT * FROM prompts WHERE id = ?", (prompt_id,)).fetchone()
    finally:
        con.close()
    return _row_to_dict(row) if row else None


def create_prompt(payload: dict[str, Any]) -> dict[str, Any]:
    pid = (payload.get("id") or "").strip() or f"pr_{uuid.uuid4().hex[:10]}"
    title = (payload.get("title") or "").strip() or "未命名模板"
    body = str(payload.get("body") or "")
    kind = (payload.get("kind") or "image").strip()
    category = (payload.get("category") or "").strip()
    tags = payload.get("tags") if isinstance(payload.get("tags"), list) else []
    scope = (payload.get("scope") or "global").strip()
    vars_list = extract_vars(body)
    ts = now_ts()
    with transaction() as con:
        con.execute(
            """
            INSERT INTO prompts(
                id, title, body, kind, category, tags_json, vars_json,
                scope, builtin, version, deleted_at, created_at, updated_at
            ) VALUES(?, ?, ?, ?, ?, ?, ?, ?, 0, 1, NULL, ?, ?)
            """,
            (
                pid, title, body, kind, category,
                json.dumps(tags, ensure_ascii=False),
                json.dumps(vars_list, ensure_ascii=False),
                scope, ts, ts,
            ),
        )
        con.execute(
            "INSERT INTO prompt_versions(id, prompt_id, version, title, body, note, created_at) VALUES(?, ?, 1, ?, ?, ?, ?)",
            (f"pv_{uuid.uuid4().hex[:10]}", pid, title, body, "创建模板", ts),
        )
    return get_prompt(pid)  # type: ignore[return-value]


def update_prompt(prompt_id: str, payload: dict[str, Any]) -> dict[str, Any] | None:
    cur = get_prompt(prompt_id)
    if not cur:
        return None
    title = (payload["title"].strip() if "title" in payload else cur["title"]) or cur["title"]
    body = str(payload["body"]) if "body" in payload else cur["body"]
    kind = (payload.get("kind") or cur["kind"]).strip()
    category = payload["category"].strip() if isinstance(payload.get("category"), str) else cur["category"]
    tags = payload["tags"] if isinstance(payload.get("tags"), list) else cur["tags"]
    scope = (payload.get("scope") or cur["scope"]).strip()
    note = str(payload.get("note") or "更新模板")
    vars_list = extract_vars(body)
    new_ver = int(cur["version"]) + (1 if body != cur["body"] or title != cur["title"] else 0)
    ts = now_ts()
    with transaction() as con:
        con.execute(
            """
            UPDATE prompts SET title=?, body=?, kind=?, category=?, tags_json=?, vars_json=?,
                scope=?, version=?, updated_at=?
            WHERE id=?
            """,
            (
                title, body, kind, category,
                json.dumps(tags, ensure_ascii=False),
                json.dumps(vars_list, ensure_ascii=False),
                scope, new_ver, ts, prompt_id,
            ),
        )
        if new_ver != int(cur["version"]):
            con.execute(
                "INSERT INTO prompt_versions(id, prompt_id, version, title, body, note, created_at) VALUES(?, ?, ?, ?, ?, ?, ?)",
                (f"pv_{uuid.uuid4().hex[:10]}", prompt_id, new_ver, title, body, note, ts),
            )
    return get_prompt(prompt_id)


def list_versions(prompt_id: str) -> list[dict[str, Any]]:
    con = connect()
    try:
        rows = con.execute(
            "SELECT * FROM prompt_versions WHERE prompt_id = ? ORDER BY version DESC",
            (prompt_id,),
        ).fetchall()
    finally:
        con.close()
    return [dict(r) for r in rows]


def delete_prompt(prompt_id: str) -> bool:
    with transaction() as con:
        cur = con.execute("UPDATE prompts SET deleted_at = ? WHERE id = ?", (now_ts(), prompt_id))
    return cur.rowcount > 0
