"""Aliyun DashScope native image generation adapter (qwen-image / wanx)."""
from __future__ import annotations

import time
from typing import Any

import httpx

from providers import net
from providers.base import (
    BaseAdapter,
    GenerateRequest,
    GenerateResult,
    RATIO_TO_SIZE,
    UpstreamError,
    raise_for_upstream_status,
    read_json_response,
    summarize_upstream_payload,
)


class DashScopeAdapter(BaseAdapter):
    adapter_type = "dashscope"

    def list_models(self) -> list[dict[str, Any]]:
        presets = [
            (self.default_image_model or "qwen-image", "image"),
            ("qwen-image-plus", "image"),
            ("qwen-image-edit", "image"),
            ("wanx2.1-t2i-turbo", "image"),
            ("wanx2.1-t2i-plus", "image"),
            ("qwen-plus", "text"),
        ]
        seen: set[str] = set()
        out = []
        for mid, kind in presets:
            if mid and mid not in seen:
                seen.add(mid)
                out.append({"id": mid, "kind": kind, "owned_by": "dashscope"})
        return out

    def test_connection(self) -> dict[str, Any]:
        if not self.api_key:
            raise RuntimeError("请先填写 DashScope API Key")
        return {"ok": True, "models_count": len(self.list_models()), "models": self.list_models(), "note": "DashScope 原生模式（预设模型目录）"}

    def generate_image(self, req: GenerateRequest) -> GenerateResult:
        if not self.api_key:
            raise RuntimeError("DashScope 未配置 API Key")
        model = (req.model or self.default_image_model or "qwen-image").strip()
        size = (req.size or RATIO_TO_SIZE.get(req.ratio, "1024x1024")).replace("x", "*").replace("X", "*")
        base = (self.base_url or "https://dashscope.aliyuncs.com/api/v1").rstrip("/")
        url = f"{base}/services/aigc/text2image/image-synthesis"
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
            "X-DashScope-Async": "enable",
        }
        body: dict[str, Any] = {
            "model": model,
            "input": {"prompt": req.prompt},
            "parameters": {"size": size, "n": max(1, min(4, int(req.n or 1)))},
        }
        if req.negative_prompt:
            body["input"]["negative_prompt"] = req.negative_prompt

        with net.client(timeout=self.timeout(), follow_redirects=True) as client:
            r = client.post(url, headers=headers, json=body)
            raise_for_upstream_status(r, label="DashScope 提交失败", url=url, model=model)
            j = read_json_response(r, label="DashScope 提交", url=url, model=model)
            task_id = (j.get("output") or {}).get("task_id")
            if not task_id:
                raise UpstreamError(
                    "DashScope 未返回 task_id",
                    status=r.status_code,
                    body=summarize_upstream_payload(j),
                    url=url,
                    model=model,
                )

            deadline = time.time() + self.timeout()
            task_url = f"{base}/tasks/{task_id}"
            last = ""
            while time.time() < deadline:
                time.sleep(2.5)
                tr = client.get(task_url, headers={"Authorization": f"Bearer {self.api_key}"}, timeout=30.0)
                if tr.status_code >= 400:
                    last = f"轮询 HTTP {tr.status_code}: {tr.text[:300]}"
                    continue
                try:
                    tj = tr.json()
                except Exception:
                    last = f"轮询返回非 JSON: {tr.text[:300]}"
                    continue
                out_obj = tj.get("output") or {}
                st = str(out_obj.get("task_status") or "").upper()
                if st == "FAILED":
                    msg = str(out_obj.get("message") or "DashScope 生成失败")
                    raise UpstreamError(
                        f"DashScope 生成失败：{msg}",
                        status=tr.status_code,
                        body=summarize_upstream_payload(tj),
                        url=task_url,
                        model=model,
                        hint=msg,
                    )
                if st == "SUCCEEDED":
                    results = out_obj.get("results") or []
                    imgs: list[tuple[bytes, str]] = []
                    for item in results:
                        img_url = item.get("url")
                        if img_url:
                            ir = client.get(img_url, timeout=60.0)
                            if ir.status_code >= 400:
                                last = f"下载结果图 HTTP {ir.status_code}"
                                continue
                            ct = (ir.headers.get("content-type") or "image/png").split(";")[0].strip()
                            imgs.append((ir.content, ct))
                    if not imgs:
                        raise UpstreamError(
                            "DashScope 返回成功但无图片 URL",
                            status=tr.status_code,
                            body=summarize_upstream_payload(tj),
                            url=task_url,
                            model=model,
                        )
                    return GenerateResult(images=imgs, model_used=model)
                last = f"task_status={st or '未知'}"
            raise UpstreamError(
                f"DashScope 任务超时（task_id={task_id}，最后一次轮询：{last or '无响应'}）",
                status=200,
                body=last,
                url=task_url,
                model=model,
            )

    def chat_completion(self, messages: list[dict[str, Any]], model: str = "", temperature: float = 0.7) -> str:
        if not self.api_key:
            raise RuntimeError("DashScope 未配置 API Key")
        use_model = (model or self.default_text_model or "qwen-plus").strip()
        url = "https://dashscope.aliyuncs.com/compatible-mode/v1/chat/completions"
        with net.client(timeout=90.0, follow_redirects=True) as client:
            r = client.post(
                url,
                headers={"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"},
                json={"model": use_model, "messages": messages, "temperature": temperature},
            )
            raise_for_upstream_status(r, label="DashScope 文本模型失败", url=url, model=use_model)
            data = read_json_response(r, label="DashScope 文本模型", url=url, model=use_model)
        return str(((data.get("choices") or [{}])[0].get("message") or {}).get("content") or "").strip()
