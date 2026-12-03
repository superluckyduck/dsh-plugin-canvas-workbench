"""MiniMax native /image_generation adapter (image-01)."""
from __future__ import annotations

import base64
from typing import Any

import httpx

from providers import net
from providers.base import (
    BaseAdapter,
    GenerateRequest,
    GenerateResult,
    SIZE_TO_RATIO,
    UpstreamError,
    raise_for_upstream_status,
    read_json_response,
    summarize_upstream_payload,
)


class MiniMaxAdapter(BaseAdapter):
    adapter_type = "minimax"

    def list_models(self) -> list[dict[str, Any]]:
        mid = self.default_image_model or "image-01"
        return [{"id": mid, "kind": "image", "owned_by": "minimax"}]

    def test_connection(self) -> dict[str, Any]:
        if not self.api_key:
            raise RuntimeError("请先填写 MiniMax API Key")
        return {"ok": True, "models_count": 1, "models": self.list_models(), "note": "MiniMax 原生图像接口（预设模型目录）"}

    def generate_image(self, req: GenerateRequest) -> GenerateResult:
        if not self.api_key:
            raise RuntimeError("MiniMax 未配置 API Key")
        model = (req.model or self.default_image_model or "image-01").strip()
        ratio = req.ratio or SIZE_TO_RATIO.get(req.size, "1:1")
        if ratio not in ("1:1", "16:9", "4:3", "3:2", "2:3", "3:4", "9:16", "21:9"):
            ratio = "1:1"
        base = (self.base_url or "https://api.minimaxi.com/v1").rstrip("/")
        url = f"{base}/image_generation"
        body: dict[str, Any] = {
            "model": model,
            "prompt": req.prompt,
            "aspect_ratio": ratio,
            "n": max(1, min(9, int(req.n or 1))),
            "response_format": "base64",
        }
        if req.images:
            body["subject_reference"] = [{"type": "character", "image_file": req.images[0].as_data_url()}]

        with net.client(timeout=self.timeout(), follow_redirects=True) as client:
            r = client.post(
                url,
                headers={"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"},
                json=body,
            )
            raise_for_upstream_status(r, label="MiniMax 生图失败", url=url, model=model)
            j = read_json_response(r, label="MiniMax", url=url, model=model)
            b64_list = (j.get("data") or {}).get("image_base64") or []
            if not b64_list:
                base_resp = j.get("base_resp") or {}
                msg = base_resp.get("status_msg") or "未返回图像"
                raise UpstreamError(
                    f"MiniMax 未返回图像：{msg}",
                    status=r.status_code,
                    body=summarize_upstream_payload(j),
                    url=url,
                    model=model,
                    hint=str(msg),
                )
            imgs = [(base64.b64decode(item), "image/jpeg") for item in b64_list]
            return GenerateResult(images=imgs, model_used=model)

    def chat_completion(self, messages: list[dict[str, Any]], model: str = "", temperature: float = 0.7) -> str:
        raise RuntimeError("MiniMax 图像渠道暂不支持文本润色，请在全局设置中选择支持文本的上游")
