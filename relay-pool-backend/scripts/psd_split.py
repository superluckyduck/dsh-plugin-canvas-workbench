"""SAM2 自动元素分割 -> 分层 PSD.

对每张上传图片用 SAM2 自动分割出多个语义元素，每个元素单独一层（只存 bbox，
带 top/left 偏移，PSD 保持小巧）；Background 挖空元素区域，这样在 Photoshop
里移动某个 Element 层时，原位置真正空出来。所有层叠起来还原原图。
绕开 ChatGPT 代码沙箱（无 psd 库、无 DNS），在号池服务器本地完成。
"""
from __future__ import annotations

import base64
import io
import os
import re
import time
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageDraw
from psd_tools import PSDImage

MODEL_DIR = "/home/ubuntu/relay-pool/models/sam2_torch"
SIZE = 1024
IMAGENET_MEAN = np.array([0.485, 0.456, 0.406], dtype=np.float32).reshape(1, 3, 1, 1)
IMAGENET_STD = np.array([0.229, 0.224, 0.225], dtype=np.float32).reshape(1, 3, 1, 1)

_torch = None
_model = None


@dataclass
class SplitPsdResult:
    conversation_id: str
    primary_path: Path
    zip_path: Path
    element_count: int = 0


def _ensure_model():
    global _torch, _model
    if _model is None:
        import torch
        from transformers import Sam2Model
        try:
            torch.set_num_threads(2)
        except Exception:
            pass
        _torch = torch
        _model = Sam2Model.from_pretrained(MODEL_DIR, local_files_only=True)
        _model.eval()
    return _torch, _model


def _decode_image(base64_image: str, index: int) -> Image.Image:
    raw = str(base64_image or "").strip()
    if not raw:
        raise ValueError("base64 image is empty")
    payload = raw
    m = re.match(r"^data:([^;]+);base64,(.*)$", raw, re.IGNORECASE | re.DOTALL)
    if m:
        payload = str(m.group(2) or "").strip()
    data = base64.b64decode(payload)
    img = Image.open(io.BytesIO(data))
    img.load()
    return img.convert("RGB")


def _preprocess(torch, pil):
    img = pil.convert("RGB").resize((SIZE, SIZE), Image.Resampling.BICUBIC)
    arr = np.asarray(img, dtype=np.float32) / 255.0
    x = torch.from_numpy(arr).permute(2, 0, 1).unsqueeze(0).contiguous().numpy()
    x = (x - IMAGENET_MEAN) / IMAGENET_STD
    return torch.from_numpy(x).contiguous()


def _decode_points(torch, model, embeddings, points_1024, labels):
    pts = torch.tensor(points_1024, dtype=torch.float32).unsqueeze(0).unsqueeze(2)
    lbl = torch.tensor(labels, dtype=torch.long).unsqueeze(0).unsqueeze(2)
    with torch.no_grad():
        out = model.forward(
            input_points=pts, input_labels=lbl,
            image_embeddings=embeddings, multimask_output=False,
        )
    masks = out.pred_masks[0].cpu().numpy() > 0.0
    scores = out.iou_scores[0].cpu().numpy()
    if masks.ndim == 4:
        masks = masks[:, 0]
    if scores.ndim == 2:
        scores = scores[:, 0]
    return masks, scores


def _sharpness(mask, rgb):
    """Laplacian variance inside the (eroded) mask: in-focus subjects score high,
    defocused/bokeh background scores low. Used to drop blurry blobs."""
    import cv2
    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    lap = cv2.Laplacian(gray, cv2.CV_64F, ksize=3)
    inner = cv2.erode(mask.astype(np.uint8), np.ones((7, 7), np.uint8)).astype(bool)
    if int(inner.sum()) < 80:
        return 0.0
    return float(np.var(lap[inner]))


def _split_image(torch, model, pil, grid=12, score_thresh=0.75, min_area_ratio=0.01,
                 max_masks=8, iou_dedup=0.85, sharp_ratio=0.45, sharp_floor=20.0):
    import cv2
    W0, H0 = pil.size
    rgb = np.asarray(pil.convert("RGB"))
    pv = _preprocess(torch, pil)
    with torch.no_grad():
        emb = model.get_image_embeddings(pv)
    pts = []
    for gy in range(grid):
        for gx in range(grid):
            pts.append([(gx + 0.5) / grid * SIZE, (gy + 0.5) / grid * SIZE])
    labels = [1] * len(pts)
    all_masks, all_scores = [], []
    for s in range(0, len(pts), 64):
        masks, scores = _decode_points(torch, model, emb, pts[s:s+64], labels[s:s+64])
        for i in range(len(masks)):
            all_masks.append(masks[i])
            all_scores.append(float(scores[i]))
    order = np.argsort(all_scores)[::-1]
    kept = []
    for idx in order:
        if all_scores[idx] < score_thresh:
            continue
        m = all_masks[idx]
        if any(np.logical_and(m, km).sum() / max(np.logical_or(m, km).sum(), 1) > iou_dedup for km in kept):
            continue
        kept.append(m)
        if len(kept) >= max_masks * 3:
            break
    # resize to native resolution and score sharpness of each candidate
    cands = []
    for m in kept:
        mi = Image.fromarray((m * 255).astype(np.uint8)).resize((W0, H0), Image.Resampling.BILINEAR)
        ma = np.asarray(mi) > 127
        area = int(ma.sum())
        if area < min_area_ratio * W0 * H0:
            continue
        cands.append((ma, _sharpness(ma, rgb), area))
    if not cands:
        return []
    # keep only in-focus subjects; drop defocused/bokeh blobs
    sharp_vals = [c[1] for c in cands]
    thr = max(sharp_floor, sharp_ratio * max(sharp_vals))
    cands = [c for c in cands if c[1] >= thr]
    # prefer sharp + reasonably large subjects first
    cands.sort(key=lambda c: c[1] * (c[2] ** 0.5), reverse=True)
    # remove small disconnected specks/noise inside each mask (keep largest component)
    import cv2
    clean = []
    for ma, sh, ar in cands:
        n, labels, stats, _ = cv2.connectedComponentsWithStats(ma.astype(np.uint8), 8)
        if n <= 1:
            cm = ma
        else:
            biggest = 1 + np.argmax(stats[1:, cv2.CC_STAT_AREA])
            cm = labels == biggest
        carea = int(cm.sum())
        if carea < min_area_ratio * W0 * H0:
            continue
        # drop thin slivers (window-sill edges etc): low fill ratio in bbox
        ys, xs = np.where(cm)
        bw, bh = int(xs.max() - xs.min()) + 1, int(ys.max() - ys.min()) + 1
        fill = carea / max(bw * bh, 1)
        print(f'[cand] area={carea} bbox={bw}x{bh} fill={fill:.2f} sh={sh:.0f}', flush=True)
        if fill < 0.5:
            continue
        clean.append((cm, sh, carea))
    cands = clean
    # spatial de-dup: two masks covering the same subject (e.g. two cat masks)
    # -> keep the larger/cleaner one only
    results = []
    for ma, sh, ar in cands:
        dup = False
        for km in results:
            inter = np.logical_and(ma, km).sum()
            small = min(int(ma.sum()), int(km.sum()))
            if small and inter / small > 0.55:
                dup = True
                break
        if dup:
            continue
        results.append(ma)
        if len(results) >= max_masks:
            break
    print(f'[split] cand={len(sharp_vals)} sharp_max={max(sharp_vals):.1f} '
          f'thr={thr:.1f} clean={len(cands)} dedup={len(results)}', flush=True)
    return results


def export_psd_split(base64_images: list[str], output_dir: str | Path,
                     conversation_id: str = "local", grid: int = 12,
                     score: float = 0.75, iou: float = 0.85,
                     minarea: float = 0.01) -> SplitPsdResult:
    if not base64_images:
        raise ValueError("base64_images is empty")
    torch, model = _ensure_model()
    out = Path(output_dir).expanduser().resolve()
    out.mkdir(parents=True, exist_ok=True)

    images = [_decode_image(b, i) for i, b in enumerate(base64_images, 1)]
    canvas_w = max(im.width for im in images)
    canvas_h = max(im.height for im in images)

    import cv2
    bg = np.full((canvas_h, canvas_w, 3), 255, dtype=np.uint8)
    layers: list[tuple[Image.Image, int, int, str]] = []
    total = 0
    for im in images:
        masks = _split_image(torch, model, im, grid=grid, score_thresh=score,
                             iou_dedup=iou, min_area_ratio=minarea)
        rgb = np.asarray(im.convert("RGB"))
        h, w = rgb.shape[:2]
        # Background = original picture with subject regions inpainted (fill from
        # surrounding pixels), so moving a layer reveals plausible background,
        # not a white hole. Bokeh/blurry areas were dropped as layers, so they
        # simply stay in the background as-is.
        hole = np.zeros((h, w), dtype=np.uint8)
        refined = []
        kernel = np.ones((5, 5), np.uint8)
        for m in masks:
            # edge refine: close small gaps then light feather the alpha
            mm = cv2.morphologyEx(m.astype(np.uint8), cv2.MORPH_CLOSE, kernel).astype(bool)
            refined.append(mm)
            hole[mm] = 255
        if hole.any():
            hole = cv2.dilate(hole, kernel, iterations=1)
            bg_bgr = cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)
            filled = cv2.inpaint(bg_bgr, hole, 7, cv2.INPAINT_TELEA)
            bg[:h, :w] = cv2.cvtColor(filled, cv2.COLOR_BGR2RGB)
        else:
            bg[:h, :w] = rgb
        for j, m in enumerate(refined):
            ys, xs = np.where(m)
            if not len(xs):
                continue
            x0, y0, x1, y1 = int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1
            crop_rgb = rgb[y0:y1, x0:x1]
            alpha = m[y0:y1, x0:x1].astype(np.uint8) * 255
            alpha = cv2.GaussianBlur(alpha, (3, 3), 0.6)
            rgba = Image.fromarray(np.dstack([crop_rgb, alpha]), "RGBA")
            layers.append((rgba, y0, x0, f"Element_{total + j + 1}"))
        total += len(refined)

    psd = PSDImage.new("RGB", (canvas_w, canvas_h))
    psd.create_pixel_layer(Image.fromarray(bg), "Background")
    for rgba, top, left, name in layers:
        psd.create_pixel_layer(rgba, name, top=top, left=left)
    psd_path = out / "result.psd"
    psd.save(psd_path)

    # preview strip for visual check
    if layers:
        th, gap, pad = 200, 12, 20
        thumbs = [(img.copy(), name) for img, _, _, name in layers[:14]]
        widths = [min(220, max(40, int(t.width * th / max(t.height, 1)))) for t, _ in thumbs]
        total_w = pad * 2 + sum(widths) + gap * (len(thumbs) - 1)
        canvas = Image.new("RGB", (max(total_w, 300), th + pad * 2 + 34), (238, 238, 238))
        d = ImageDraw.Draw(canvas)
        x = pad
        for (t, lbl), tw in zip(thumbs, widths):
            thh = max(1, int(t.height * tw / max(t.width, 1)))
            tt = t.resize((tw, thh))
            cell = Image.new("RGB", (tw, th), (255, 255, 255))
            cell.paste(tt, (0, (th - thh) // 2), tt)
            canvas.paste(cell, (x, pad))
            d.text((x, pad + th + 6), lbl, fill=(50, 50, 50))
            x += tw + gap
        canvas.save(out / "preview.png")

    zip_path = out / "layers.zip"
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("result.psd", psd_path.read_bytes())
        for idx, (rgba, _, _, name) in enumerate(layers, 1):
            buf = io.BytesIO()
            rgba.save(buf, format="PNG")
            zf.writestr(f"{name}.png", buf.getvalue())

    return SplitPsdResult(
        conversation_id=conversation_id,
        primary_path=psd_path,
        zip_path=zip_path,
        element_count=total,
    )
