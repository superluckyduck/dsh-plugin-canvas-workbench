"""Unified concurrent image generation & editing job runner."""
from __future__ import annotations

import io
import threading
import time
import uuid
import zipfile
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from core.blobs import decode_data_url, get_blob_bytes, save_bytes
from providers.base import GenerateRequest, ImageInput, RATIO_TO_SIZE, UpstreamError
from providers.registry import get_adapter
from services.history_svc import record_history
from services.settings_svc import get_all_settings
from services.upstreams_svc import resolve_upstream


def error_detail(exc: BaseException) -> dict[str, Any]:
    """Structured error payload for the UI (keeps the raw upstream response)."""
    if isinstance(exc, UpstreamError):
        return {"kind": "upstream", **exc.detail()}
    return {"kind": "internal", "message": str(exc), "hint": "", "status": 0, "url": "", "model": "", "body": ""}


class JobManager:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._jobs: dict[str, dict[str, Any]] = {}
        self._pool = ThreadPoolExecutor(max_workers=8, thread_name_prefix="cw-gen")

    def _prepare_inputs(
        self,
        *,
        blob_shas: list[str] | None = None,
        data_urls: list[str] | None = None,
        raw_images: list[tuple[bytes, str, str]] | None = None,
    ) -> tuple[list[ImageInput], list[str]]:
        inputs: list[ImageInput] = []
        recorded_shas: list[str] = []

        for sha in (blob_shas or []):
            got = get_blob_bytes(sha)
            if got:
                b, mime = got
                inputs.append(ImageInput(data=b, mime=mime, filename=f"{sha[:10]}.png"))
                recorded_shas.append(sha)

        for idx, du in enumerate(data_urls or []):
            if not du:
                continue
            b, mime = decode_data_url(du)
            info = save_bytes(b, mime=mime)
            inputs.append(ImageInput(data=b, mime=info["mime"], filename=f"input-{idx+1}.{info['ext']}"))
            recorded_shas.append(info["sha256"])

        for idx, (b, mime, fname) in enumerate(raw_images or []):
            info = save_bytes(b, mime=mime, filename=fname)
            inputs.append(ImageInput(data=b, mime=info["mime"], filename=fname or f"upload-{idx+1}.{info['ext']}"))
            recorded_shas.append(info["sha256"])

        return inputs, recorded_shas

    def execute_sync(
        self,
        *,
        prompt: str,
        upstream_id: str | None = None,
        model: str = "",
        size: str = "",
        ratio: str = "",
        n: int = 1,
        negative_prompt: str = "",
        transparent: bool = False,
        source_page: str = "canvas",
        mode: str = "",
        batch_id: str = "",
        blob_shas: list[str] | None = None,
        data_urls: list[str] | None = None,
        raw_images: list[tuple[bytes, str, str]] | None = None,
        meta: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        # Allow "upstream_id:model_name" shorthand
        if not upstream_id and ":" in (model or ""):
            maybe_up, maybe_m = model.split(":", 1)
            if maybe_up.startswith("up_"):
                upstream_id = maybe_up
                model = maybe_m

        upstream = resolve_upstream(upstream_id, include_secret=True)
        if not upstream:
            raise RuntimeError("尚未配置任何可用的上游生图渠道，请先点击右上角「⚙ 上游与设置」添加上游。")

        settings = get_all_settings()
        use_ratio = ratio or settings.get("default_ratio") or "1:1"
        use_size = size or RATIO_TO_SIZE.get(use_ratio, settings.get("default_size") or "1024x1024")
        inputs, input_shas = self._prepare_inputs(blob_shas=blob_shas, data_urls=data_urls, raw_images=raw_images)
        eff_mode = mode or ("edit" if inputs else "generate")

        adapter = get_adapter(upstream)
        req = GenerateRequest(
            prompt=prompt,
            model=model or upstream.get("default_image_model") or "",
            size=use_size,
            ratio=use_ratio,
            n=max(1, min(4, int(n or 1))),
            negative_prompt=negative_prompt,
            transparent=transparent,
            images=inputs,
        )

        t0 = time.perf_counter()
        try:
            result = adapter.generate_image(req)
        except Exception as exc:
            elapsed = int((time.perf_counter() - t0) * 1000)
            detail = error_detail(exc)
            record_history(
                source_page=source_page,
                batch_id=batch_id,
                upstream_id=upstream["id"],
                upstream_name=upstream["name"],
                model=req.model,
                mode=eff_mode,
                prompt=prompt,
                negative_prompt=negative_prompt,
                size=use_size,
                ratio=use_ratio,
                input_blobs=input_shas,
                output_blob_sha=None,
                status="error",
                error=str(exc),
                elapsed_ms=elapsed,
                meta={**(meta or {}), "error_detail": detail},
            )
            raise

        elapsed = int((time.perf_counter() - t0) * 1000)
        outputs: list[dict[str, Any]] = []
        for img_bytes, img_mime in result.images:
            binfo = save_bytes(img_bytes, mime=img_mime)
            hist = record_history(
                source_page=source_page,
                batch_id=batch_id,
                upstream_id=upstream["id"],
                upstream_name=upstream["name"],
                model=result.model_used,
                mode=eff_mode,
                prompt=prompt,
                negative_prompt=negative_prompt,
                size=use_size,
                ratio=use_ratio,
                input_blobs=input_shas,
                output_blob_sha=binfo["sha256"],
                width=binfo["width"],
                height=binfo["height"],
                status="done",
                elapsed_ms=elapsed,
                meta={**(meta or {}), **({"revised_prompt": result.revised_prompt} if result.revised_prompt else {})},
            )
            outputs.append({"blob": binfo, "history": hist})

        return {
            "ok": True,
            "upstream_id": upstream["id"],
            "upstream_name": upstream["name"],
            "model": result.model_used,
            "elapsed_ms": elapsed,
            "outputs": outputs,
        }

    def submit_batch(self, items: list[dict[str, Any]], *, source_page: str = "panel") -> dict[str, Any]:
        batch_id = f"bat_{uuid.uuid4().hex[:10]}"
        now = time.time()
        job_records: list[dict[str, Any]] = []
        for idx, item in enumerate(items):
            jid = f"job_{uuid.uuid4().hex[:12]}"
            rec: dict[str, Any] = {
                "id": jid,
                "batch_id": batch_id,
                "index": idx,
                "title": str(item.get("title") or f"任务 {idx + 1}"),
                "status": "queued",
                "error": "",
                "error_detail": {},
                "prompt": str(item.get("prompt") or ""),
                "upstream_id": str(item.get("upstream_id") or ""),
                "model": str(item.get("model") or ""),
                "size": str(item.get("size") or ""),
                "ratio": str(item.get("ratio") or ""),
                "outputs": [],
                "created_at": now,
                "finished_at": 0.0,
                "cancelled": False,
            }
            with self._lock:
                self._jobs[jid] = rec
            job_records.append(rec)
            self._pool.submit(self._run_job, jid, item, source_page, batch_id)

        return {"batch_id": batch_id, "jobs": job_records}

    def _run_job(self, job_id: str, item: dict[str, Any], source_page: str, batch_id: str) -> None:
        with self._lock:
            rec = self._jobs.get(job_id)
            if not rec or rec.get("cancelled"):
                return
            rec["status"] = "running"

        try:
            res = self.execute_sync(
                prompt=str(item.get("prompt") or ""),
                upstream_id=item.get("upstream_id") or None,
                model=str(item.get("model") or ""),
                size=str(item.get("size") or ""),
                ratio=str(item.get("ratio") or ""),
                n=int(item.get("n") or 1),
                negative_prompt=str(item.get("negative_prompt") or ""),
                transparent=bool(item.get("transparent")),
                source_page=source_page,
                mode=str(item.get("mode") or ""),
                batch_id=batch_id,
                blob_shas=item.get("blob_shas") or [],
                data_urls=item.get("data_urls") or [],
                meta={"title": item.get("title") or ""},
            )
            with self._lock:
                rec = self._jobs.get(job_id)
                if rec:
                    rec["status"] = "done"
                    rec["outputs"] = res["outputs"]
                    rec["model"] = res["model"]
                    rec["upstream_id"] = res["upstream_id"]
                    rec["finished_at"] = time.time()
        except Exception as exc:
            with self._lock:
                rec = self._jobs.get(job_id)
                if rec:
                    rec["status"] = "error"
                    rec["error"] = str(exc)
                    rec["error_detail"] = error_detail(exc)
                    rec["finished_at"] = time.time()

    def get_job(self, job_id: str) -> dict[str, Any] | None:
        with self._lock:
            rec = self._jobs.get(job_id)
            return dict(rec) if rec else None

    def list_jobs(self, batch_id: str = "") -> list[dict[str, Any]]:
        with self._lock:
            rows = list(self._jobs.values())
        if batch_id:
            rows = [r for r in rows if r.get("batch_id") == batch_id]
        rows.sort(key=lambda r: (r.get("created_at", 0), r.get("index", 0)), reverse=True)
        return [dict(r) for r in rows[:100]]

    def cancel_job(self, job_id: str) -> bool:
        with self._lock:
            rec = self._jobs.get(job_id)
            if not rec:
                return False
            rec["cancelled"] = True
            if rec["status"] == "queued":
                rec["status"] = "cancelled"
            return True


JOBS = JobManager()


def build_zip_bytes(blob_shas: list[str]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for idx, sha in enumerate(blob_shas, start=1):
            got = get_blob_bytes(sha)
            if not got:
                continue
            data, mime = got
            ext = "jpg" if "jpeg" in mime else ("webp" if "webp" in mime else "png")
            zf.writestr(f"image_{idx:03d}_{sha[:8]}.{ext}", data)
    return buf.getvalue()
