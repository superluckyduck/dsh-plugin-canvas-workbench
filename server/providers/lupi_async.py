"""LUPI async-task image provider adapter (Idempotency-Key + polling)."""
from __future__ import annotations

import time
import uuid
from typing import Any

import httpx

from providers import net
from providers.base import (
    GenerateRequest,
    GenerateResult,
    RATIO_TO_SIZE,
    UpstreamError,
    describe_empty_payload,
    extract_images_from_openai_json,
    raise_for_upstream_status,
    read_json_response,
    summarize_upstream_payload,
)
from providers.openai_compat import OpenAICompatAdapter


class LupiAsyncAdapter(OpenAICompatAdapter):
    adapter_type = "lupi"

    def _origin(self) -> str:
        u = self.base_url.rstrip("/")
        if u.endswith("/v1"):
            return u[:-3]
        return u

    def list_models(self) -> list[dict[str, Any]]:
        try:
            models = super().list_models()
            if models:
                return models
        except Exception:
            pass
        presets = [self.default_image_model or "gpt-image-2", "image-2.6", "gpt-image-2.5-flare"]
        seen: set[str] = set()
        out = []
        for m in presets:
            if m and m not in seen:
                seen.add(m)
                out.append({"id": m, "kind": "image", "owned_by": "lupi"})
        return out

    def generate_image(self, req: GenerateRequest) -> GenerateResult:
        model = (req.model or self.default_image_model or "gpt-image-2").strip()
        size = req.size or RATIO_TO_SIZE.get(req.ratio, "1024x1024")
        root = self._root()
        endpoint = f"{root}/images/edits" if req.images else f"{root}/images/generations"
        headers = {**self.headers(), "Idempotency-Key": str(uuid.uuid4())}

        with net.client(timeout=self.timeout(), follow_redirects=True) as client:
            if req.images:
                files = [
                    ("image", (img.filename or f"ref-{i+1}.png", img.data, img.mime))
                    for i, img in enumerate(req.images)
                ]
                data = {
                    "model": model,
                    "prompt": req.prompt,
                    "n": str(max(1, min(4, int(req.n or 1)))),
                    "size": size,
                }
                resp = client.post(endpoint, headers=headers, data=data, files=files)
            else:
                body: dict[str, Any] = {
                    "model": model,
                    "prompt": req.prompt,
                    "n": max(1, min(4, int(req.n or 1))),
                    "size": size,
                }
                if req.transparent:
                    body["background"] = "transparent"
                resp = client.post(
                    endpoint,
                    headers={**headers, "Content-Type": "application/json"},
                    json=body,
                )

            raise_for_upstream_status(resp, label="LUPI 请求失败", url=endpoint, model=model)
            payload = read_json_response(resp, label="LUPI", url=endpoint, model=model)
            submitted = summarize_upstream_payload(payload)

            task_id = payload.get("task_id") or payload.get("id")
            if task_id and (resp.status_code == 202 or payload.get("status") in ("queued", "running", "pending")):
                payload = self._poll_task(client, str(task_id))

            imgs = extract_images_from_openai_json(payload, client)
            if not imgs:
                raise UpstreamError(
                    f"LUPI 返回成功但未包含图像数据：{describe_empty_payload(payload)}",
                    status=resp.status_code,
                    body=(f"--- 提交响应 ---\n{submitted}\n\n--- 结果响应 ---\n{summarize_upstream_payload(payload)}"
                          if submitted else summarize_upstream_payload(payload)),
                    url=endpoint,
                    model=model,
                )
            return GenerateResult(images=imgs, model_used=model)

    def _poll_task(self, client: httpx.Client, task_id: str) -> dict[str, Any]:
        interval = max(1.0, float(self.config.get("poll_interval_sec") or 3))
        deadline = time.time() + self.timeout()
        origin = self._origin()
        poll_url = f"{origin}/api/image-tasks?ids={task_id}"
        last = ""
        while time.time() < deadline:
            time.sleep(interval)
            r = client.get(poll_url, headers=self.headers(), timeout=30.0)
            if r.status_code >= 400:
                last = f"轮询 HTTP {r.status_code}: {r.text[:300]}"
                continue
            try:
                j = r.json()
            except Exception:
                last = f"轮询返回非 JSON: {r.text[:300]}"
                continue
            tasks = j.get("tasks") or ([j] if isinstance(j, dict) else [])
            task = tasks[0] if tasks else {}
            st = str(task.get("status") or "").lower()
            if st in ("failed", "error", "canceled"):
                raise UpstreamError(
                    str(task.get("error") or "LUPI 异步任务失败"),
                    status=200,
                    body=summarize_upstream_payload(task),
                    url=poll_url,
                    model=str(task.get("model") or ""),
                )
            if st in ("succeeded", "completed", "done") or task.get("results") or task.get("data"):
                return {"data": task.get("results") or task.get("data") or []}
            last = f"status={task.get('status') or '未知'}"
        raise UpstreamError(
            f"LUPI 任务超时（task_id={task_id}，最后一次轮询：{last or '无响应'}）",
            status=200,
            body=last,
            url=poll_url,
        )
