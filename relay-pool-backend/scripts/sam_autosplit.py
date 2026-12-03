#!/usr/bin/env python3
"""SAM2 automatic element splitting -> layered PSD.
Each discovered mask becomes one transparent layer; Background is a copy of the
original image. Stacking all layers reconstructs the source exactly.
"""
import sys, os, time, json, argparse
import numpy as np
import torch
from PIL import Image, ImageDraw
from transformers import Sam2Model
from psd_tools import PSDImage

MODEL_DIR = '/home/ubuntu/relay-pool/models/sam2_torch'
SIZE = 1024

IMAGENET_MEAN = np.array([0.485, 0.456, 0.406], dtype=np.float32).reshape(1,3,1,1)
IMAGENET_STD = np.array([0.229, 0.224, 0.225], dtype=np.float32).reshape(1,3,1,1)

def preprocess(pil):
    img = pil.convert('RGB').resize((SIZE, SIZE), Image.Resampling.BICUBIC)
    arr = np.asarray(img, dtype=np.float32) / 255.0
    x = torch.from_numpy(arr).permute(2, 0, 1).unsqueeze(0).contiguous().numpy()
    x = (x - IMAGENET_MEAN) / IMAGENET_STD
    return torch.from_numpy(x).contiguous()

@torch.no_grad()
def get_embeddings(model, pixel_values):
    return model.get_image_embeddings(pixel_values)

@torch.no_grad()
def decode_points(model, embeddings, points_1024, labels):
    # SAM2 expects input_points (B, N, 1, 2) and input_labels (B, N, 1)
    pts = torch.tensor(points_1024, dtype=torch.float32).unsqueeze(0).unsqueeze(2)  # (1,N,1,2)
    lbl = torch.tensor(labels, dtype=torch.long).unsqueeze(0).unsqueeze(2)          # (1,N,1)
    out = model.forward(
        input_points=pts, input_labels=lbl,
        image_embeddings=embeddings, multimask_output=False,
    )
    # multimask_output=False -> out.pred_masks: (1,N,1,H,W) or (1,N,H,W); iou_scores (1,N,1)/(1,N)
    # pred_masks are LOGITS (float, can be negative) -> threshold to boolean
    masks = out.pred_masks[0].cpu().numpy() > 0.0
    scores = out.iou_scores[0].cpu().numpy()
    if masks.ndim == 4:
        masks = masks[:, 0]
    if scores.ndim == 2:
        scores = scores[:, 0]
    return masks, scores

def split_image(model, pil, grid=12, score_thresh=0.7, min_area_ratio=0.003,
                max_masks=20, iou_dedup=0.85, verbose=True):
    W0, H0 = pil.size
    pv = preprocess(pil)
    emb = get_embeddings(model, pv)

    # grid of positive point prompts
    pts = []
    for gy in range(grid):
        for gx in range(grid):
            x = (gx + 0.5) / grid * SIZE
            y = (gy + 0.5) / grid * SIZE
            pts.append([x, y])
    labels = [1] * len(pts)

    # batch decode in chunks
    all_masks = []
    all_scores = []
    chunk = 64
    for s in range(0, len(pts), chunk):
        masks, scores = decode_points(model, emb, pts[s:s+chunk], labels[s:s+chunk])
        # multimask_output=False: one mask per point
        for i in range(len(masks)):
            all_masks.append(masks[i])
            all_scores.append(float(scores[i]))

    # diagnostics
    if verbose:
        sc = np.array(all_scores)
        areas = [float(m.mean()) for m in all_masks]
        print(f'DIAG n_points={len(all_scores)} score min/med/max='
              f'{sc.min():.3f}/{np.median(sc):.3f}/{sc.max():.3f} '
              f'area min/med/max={min(areas):.3f}/{np.median(areas):.3f}/{max(areas):.3f}', flush=True)
    # sort by score desc, dedup by IoU, resize to original, filter by area
    order = np.argsort(all_scores)[::-1]
    kept = []
    for idx in order:
        if all_scores[idx] < score_thresh:
            continue
        m = all_masks[idx]
        dup = False
        for km in kept:
            inter = np.logical_and(m, km).sum()
            union = np.logical_or(m, km).sum()
            if union > 0 and inter / union > iou_dedup:
                dup = True
                break
        if dup:
            continue
        kept.append(m)
        if verbose and len(kept) <= 8:
            print(f'  KEEP#{len(kept)} score={all_scores[idx]:.3f} area={m.mean():.3f}', flush=True)
        if len(kept) >= max_masks:
            break

    # resize masks back to original resolution
    results = []
    for m in kept:
        mi = Image.fromarray((m * 255).astype(np.uint8)).resize((W0, H0), Image.Resampling.BILINEAR)
        ma = np.asarray(mi) > 127
        area = int(ma.sum())
        if area < min_area_ratio * W0 * H0:
            continue
        results.append(ma)
    if verbose:
        print(f'grid={grid} kept={len(kept)} final={len(results)}', flush=True)
    return results

def build_psd(pil, masks, out_dir, name):
    os.makedirs(out_dir, exist_ok=True)
    W, H = pil.size
    rgb = np.asarray(pil.convert('RGB'))
    # Background = original image with element areas carved out (white), so moving
    # an Element layer really removes it from its original spot.
    union = np.zeros((H, W), dtype=bool)
    for m in masks:
        union |= m
    bg = rgb.copy()
    bg[union] = 255
    psd = PSDImage.new(mode='RGB', size=(W, H))
    psd.create_pixel_layer(Image.fromarray(bg), name='Background')
    thumbs = []
    for j, m in enumerate(masks):
        ys, xs = np.where(m)
        if not len(xs):
            continue
        x0, y0, x1, y1 = int(xs.min()), int(ys.min()), int(xs.max())+1, int(ys.max())+1
        crop_rgb = rgb[y0:y1, x0:x1]
        crop_a = (m[y0:y1, x0:x1].astype(np.uint8) * 255)
        rgba = np.dstack([crop_rgb, crop_a])
        layer = Image.fromarray(rgba, 'RGBA')
        # layer stored at its true offset -> PSD stays small (only the bbox).
        psd.create_pixel_layer(layer, name=f'Element_{j+1}', top=y0, left=x0)
        thumbs.append((layer.copy(), f'Element_{j+1} area={int(m.sum())}'))
    psd_path = os.path.join(out_dir, f'{name}_sam.psd')
    psd.save(psd_path)
    # preview
    if thumbs:
        th = 220; gap = 14; pad = 24
        widths = [min(240, max(40, int(t.width*th/max(t.height,1)))) for t,_ in thumbs]
        total = pad*2 + sum(widths) + gap*(len(thumbs)-1)
        canvas = Image.new('RGB', (max(total, 300), th+pad*2+34), (238,238,238))
        d = ImageDraw.Draw(canvas)
        x = pad
        for (t,lbl),tw in zip(thumbs,widths):
            thh = int(t.height*tw/max(t.width,1))
            tt = t.resize((tw, max(1,thh)))
            bg = Image.new('RGB',(tw,th),(255,255,255))
            bg.paste(tt,(0,(th-thh)//2),tt)
            canvas.paste(bg,(x,pad)); d.text((x,pad+th+6),lbl,fill=(50,50,50))
            x += tw+gap
        canvas.save(os.path.join(out_dir, f'{name}_sam_preview.png'))
    return psd_path

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--input', required=True)
    ap.add_argument('--name', default='out')
    ap.add_argument('--out', default='/home/ubuntu/relay-pool/data/files/split_poc')
    ap.add_argument('--grid', type=int, default=12)
    ap.add_argument('--score', type=float, default=0.75)
    ap.add_argument('--iou', type=float, default=0.85)
    ap.add_argument('--minarea', type=float, default=0.01)
    args = ap.parse_args()
    t0 = time.time()
    print('loading model...', flush=True)
    model = Sam2Model.from_pretrained(MODEL_DIR, local_files_only=True)
    model.eval()
    print('model loaded', round(time.time()-t0,1), flush=True)
    pil = Image.open(args.input).convert('RGB')
    print('image', pil.size, flush=True)
    masks = split_image(model, pil, grid=args.grid, score_thresh=args.score,
                        iou_dedup=args.iou, min_area_ratio=args.minarea)
    t1 = time.time()
    psd = build_psd(pil, masks, args.out, args.name)
    print('RESULT elements', len(masks), 'psd_bytes', os.path.getsize(psd),
          'split_sec', round(t1-t0,1), 'total_sec', round(time.time()-t0,1), flush=True)
    print('ALL_DONE', flush=True)

if __name__ == '__main__':
    main()
