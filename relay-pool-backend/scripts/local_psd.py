"""本地 PSD 合成：绕开 ChatGPT 代码沙箱（无 psd 库、无 DNS），用号池服务器的
psd-tools + Pillow 把用户上传的图片合成为分层 PSD + 图层 zip。

设计原则：
- 每张上传图片作为一个独立图层（多图 = 多图层），保持各自原始尺寸与像素；
- 画布取所有图片的最大宽高，各图层左上角对齐（top=0,left=0），不做缩放位移；
- 附一层白色背景，保证 Photoshop 打开时可见；
- 图层名用 ASCII（psd-tools 写 mac_roman，中文会 UnicodeEncodeError）；
- 同时把每个图层导出为 PNG 打包进 zip，方便用户单独使用。
"""

from __future__ import annotations

import base64
import io
import re
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from PIL import Image
from psd_tools import PSDImage


@dataclass
class LocalPsdResult:
    conversation_id: str
    primary_path: Path
    zip_path: Path


def _decode_image(base64_image: str, index: int) -> tuple[Image.Image, str]:
    raw = str(base64_image or "").strip()
    if not raw:
        raise ValueError("base64 image is empty")
    payload = raw
    match = re.match(r"^data:([^;]+);base64,(.*)$", raw, re.IGNORECASE | re.DOTALL)
    if match:
        payload = str(match.group(2) or "").strip()
    data = base64.b64decode(payload)
    image = Image.open(io.BytesIO(data))
    image.load()
    return image.convert("RGBA"), f"Layer_{index}"


def export_psd_local(base64_images: list[str], output_dir: str | Path,
                      conversation_id: str = "local") -> LocalPsdResult:
    if not base64_images:
        raise ValueError("base64_images is empty")

    out = Path(output_dir).expanduser().resolve()
    out.mkdir(parents=True, exist_ok=True)

    layers: list[tuple[Image.Image, str]] = []
    for idx, item in enumerate(base64_images, start=1):
        img, name = _decode_image(item, idx)
        layers.append((img, name))

    canvas_w = max(img.width for img, _ in layers)
    canvas_h = max(img.height for img, _ in layers)

    psd = PSDImage.new("RGB", (canvas_w, canvas_h))
    # 白色背景层
    bg = Image.new("RGBA", (canvas_w, canvas_h), (255, 255, 255, 255))
    psd.create_pixel_layer(bg, "Background")

    layer_pngs: list[tuple[str, bytes]] = []
    for img, name in layers:
        psd.create_pixel_layer(img, name)
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        layer_pngs.append((f"{name}.png", buf.getvalue()))

    psd_path = out / "result.psd"
    psd.save(psd_path)

    zip_path = out / "layers.zip"
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("result.psd", psd_path.read_bytes())
        for fname, blob in layer_pngs:
            zf.writestr(fname, blob)

    return LocalPsdResult(
        conversation_id=conversation_id,
        primary_path=psd_path,
        zip_path=zip_path,
    )
