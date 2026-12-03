"""OpenAI-compatible /v1 provider adapter (generations, edits, chat, models)."""
from __future__ import annotations

from typing import Any

import httpx

from providers import net
from providers.base import (
    BaseAdapter,
    GenerateRequest,
    GenerateResult,
    RATIO_TO_SIZE,
    UpstreamError,
    classify_model_id,
    compact_excerpt,
    describe_empty_payload,
    extract_images_from_openai_json,
    raise_for_upstream_status,
    read_json_response,
    summarize_upstream_payload,
    summarize_upstream_text,
    upstream_error_hint,
)


def _api_root(base_url: str) -> str:
    u = base_url.rstrip("/")
    if not u:
        raise RuntimeError("上游未配置 Base URL")
    if u.endswith("/v1") or "/v1/" in u:
        return u
    return u + "/v1"


class OpenAICompatAdapter(BaseAdapter):
    adapter_type = "openai"

    def _root(self) -> str:
        return _api_root(self.base_url)

    def list_models(self) -> list[dict[str, Any]]:
        url = f"{self._root()}/models"
        with net.client(timeout=20.0, follow_redirects=True) as client:
            resp = client.get(url, headers=self.headers())
            raise_for_upstream_status(resp, label="上游模型列表失败", url=url)
            data = read_json_response(resp, label="上游模型列表", url=url)
        rows = data.get("data") if isinstance(data, dict) else (data if isinstance(data, list) else [])
        out: list[dict[str, Any]] = []
        seen: set[str] = set()
        for item in rows or []:
            mid = item.get("id") if isinstance(item, dict) else str(item)
            if not mid or mid in seen:
                continue
            seen.add(mid)
            out.append({
                "id": mid,
                "kind": classify_model_id(mid),
                "owned_by": item.get("owned_by", "") if isinstance(item, dict) else "",
            })
        out.sort(key=lambda x: (0 if x["kind"] == "image" else (1 if x["kind"] == "text" else 2), x["id"]))
        return out

    def generate_image(self, req: GenerateRequest) -> GenerateResult:
        model = (req.model or self.default_image_model or "gpt-image-1").strip()
        size = req.size or RATIO_TO_SIZE.get(req.ratio, "1024x1024")
        root = self._root()
        edits_style = str(self.config.get("edits_style") or "auto").lower()
        endpoint = f"{root}/images/edits" if req.images else f"{root}/images/generations"

        with net.client(timeout=self.timeout(), follow_redirects=True) as client:
            if req.images:
                payload = self._call_edits(client, root, model, size, req, edits_style)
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
                    headers={**self.headers(), "Content-Type": "application/json"},
                    json=body,
                )
                raise_for_upstream_status(resp, label="上游生图失败", url=endpoint, model=model)
                payload = read_json_response(resp, label="上游生图", url=endpoint, model=model)

            imgs = extract_images_from_openai_json(payload, client)
            if not imgs:
                raise UpstreamError(
                    f"上游返回成功但未包含图像数据：{describe_empty_payload(payload)}",
                    status=200,
                    body=summarize_upstream_payload(payload),
                    url=endpoint,
                    model=model,
                    hint=upstream_error_hint(payload),
                )
            revised = ""
            d0 = (payload.get("data") or [{}])[0] if isinstance(payload.get("data"), list) and payload.get("data") else {}
            if isinstance(d0, dict):
                revised = str(d0.get("revised_prompt") or "")
            return GenerateResult(images=imgs, model_used=model, revised_prompt=revised)

    def _call_edits(
        self,
        client: httpx.Client,
        root: str,
        model: str,
        size: str,
        req: GenerateRequest,
        style: str,
    ) -> dict[str, Any]:
        def do_multipart() -> httpx.Response:
            files = []
            field_name = "image[]" if len(req.images) > 1 else "image"
            for idx, img in enumerate(req.images):
                files.append((field_name, (img.filename or f"ref-{idx+1}.png", img.data, img.mime)))
            data = {
                "model": model,
                "prompt": req.prompt,
                "n": str(max(1, min(4, int(req.n or 1)))),
                "size": size,
            }
            return client.post(f"{root}/images/edits", headers=self.headers(), data=data, files=files)

        def do_json() -> httpx.Response:
            img_urls = [img.as_data_url() for img in req.images]
            body: dict[str, Any] = {
                "model": model,
                "prompt": req.prompt,
                "n": max(1, min(4, int(req.n or 1))),
                "size": size,
                "image": img_urls if len(img_urls) > 1 else img_urls[0],
                "images": img_urls,
            }
            return client.post(
                f"{root}/images/edits",
                headers={**self.headers(), "Content-Type": "application/json"},
                json=body,
            )

        endpoint = f"{root}/images/edits"
        if style == "json":
            r = do_json()
        elif style == "multipart":
            r = do_multipart()
        else:
            r = do_multipart()
            if r.status_code in (400, 404, 415, 422):
                first = r
                r2 = do_json()
                if r2.status_code < 400:
                    r = r2
                else:
                    # Both protocols failed: report the fallback body, but keep the
                    # multipart reason so the user sees what the gateway rejected.
                    raise UpstreamError(
                        f"上游图生图失败（multipart {first.status_code} / JSON {r2.status_code}）："
                        f"{compact_excerpt(summarize_upstream_text(r2.text))}",
                        status=r2.status_code,
                        body=(
                            f"--- multipart {first.status_code} ---\n{summarize_upstream_text(first.text)}\n\n"
                            f"--- json {r2.status_code} ---\n{summarize_upstream_text(r2.text)}"
                        ),
                        url=endpoint,
                        model=model,
                    )
        raise_for_upstream_status(r, label="上游图生图失败", url=endpoint, model=model)
        return read_json_response(r, label="上游图生图", url=endpoint, model=model)

    def chat_completion(self, messages: list[dict[str, Any]], model: str = "", temperature: float = 0.7) -> str:
        use_model = (model or self.default_text_model or "gpt-4o-mini").strip()
        url = f"{self._root()}/chat/completions"
        with net.client(timeout=90.0, follow_redirects=True) as client:
            resp = client.post(
                url,
                headers={**self.headers(), "Content-Type": "application/json"},
                json={"model": use_model, "messages": messages, "temperature": temperature},
            )
            raise_for_upstream_status(resp, label="上游文本模型失败", url=url, model=use_model)
            data = read_json_response(resp, label="上游文本模型", url=url, model=use_model)
        choices = data.get("choices") or []
        if choices and isinstance(choices[0], dict):
            msg = choices[0].get("message") or {}
            return str(msg.get("content") or "").strip()
        # Some gateways report quota/upstream failures as HTTP 200 with an error
        # object and no choices. Returning "" there silently wipes whatever the
        # caller was going to overwrite (e.g. the user's copy in 润色), so surface it.
        err = data.get("error") or {}
        detail = ""
        if isinstance(err, dict):
            detail = str(err.get("message") or err.get("code") or "")
        diag = data.get("diagnosis") or {}
        if not detail and isinstance(diag, dict):
            detail = str(diag.get("summary") or diag.get("label") or diag.get("code") or "")
        if detail:
            raise UpstreamError(
                f"上游文本模型失败：{detail[:400]}",
                status=resp.status_code,
                body=summarize_upstream_payload(data),
                url=url,
                model=use_model,
            )
        return ""
