"""Canvas Workbench · Unified FastAPI backend entrypoint."""
from __future__ import annotations

import os
import re
import time
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from api import assets, blobs, boards, generate, history, prompts, upstreams
from core.db import init_db
from core.paths import data_home, db_path, static_dir
from services.catalog_images_svc import ensure_background as ensure_catalog_images
from services.prompts_svc import seed_builtin_prompts
from services.upstreams_svc import list_upstreams

init_db()
seed_builtin_prompts()
# Panel previews are not shipped in the package; refill them in the background.
ensure_catalog_images()

app = FastAPI(title="Canvas Workbench", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.middleware("http")
async def cache_control(request, call_next):
    """Static pages must revalidate so edits show up without a hard refresh.

    Blob payloads are content-addressed by sha256 and can be cached forever.
    """
    response = await call_next(request)
    path = request.url.path
    if path.startswith("/api/blobs/"):
        response.headers.setdefault("Cache-Control", "public, max-age=31536000, immutable")
    elif not path.startswith("/api/") and path != "/health":
        response.headers["Cache-Control"] = "no-cache, must-revalidate"
    return response


app.include_router(upstreams.router)
app.include_router(blobs.router)
app.include_router(assets.router)
app.include_router(prompts.router)
app.include_router(history.router)
app.include_router(boards.router)
app.include_router(generate.router)


@app.get("/health")
def health() -> dict[str, object]:
    ups = list_upstreams(enabled_only=True)
    return {
        "ok": True,
        "service": "canvas-workbench",
        "version": "1.0.0",
        "data_home": str(data_home()),
        "db_path": str(db_path()),
        "upstreams_count": len(ups),
        "default_upstream": next((u["name"] for u in ups if u.get("is_default")), ""),
    }


@app.get("/")
def root_redirect() -> RedirectResponse:
    return RedirectResponse(url="/pages/canvas/", status_code=302)


# Convenience redirects for clean URLs
@app.get("/canvas")
def r_canvas() -> RedirectResponse:
    return RedirectResponse(url="/pages/canvas/", status_code=302)


@app.get("/panel")
def r_panel() -> RedirectResponse:
    return RedirectResponse(url="/pages/panel/", status_code=302)


@app.get("/editor")
def r_editor() -> RedirectResponse:
    return RedirectResponse(url="/pages/editor/", status_code=302)


@app.get("/gallery")
def r_gallery() -> RedirectResponse:
    return RedirectResponse(url="/pages/gallery/", status_code=302)


STATIC_ROOT = static_dir()

_PAGE_NAMES = {"canvas", "panel", "editor", "gallery"}
_STAMP: dict[str, object] = {"value": "", "at": 0.0}
_ASSET_LINK_RE = re.compile(r'(href|src)="(/(?:shared|pages)/[^"?#]+)"')


def asset_stamp() -> str:
    """Cache-busting stamp derived from the newest static file on disk.

    Without it a browser that cached canvas.css keeps the old copy after a
    plugin upgrade, and the UI silently shows stale layout.
    """
    now = time.time()
    if _STAMP["value"] and now - float(_STAMP["at"]) < 2.0:
        return str(_STAMP["value"])
    latest = 0.0
    for path in STATIC_ROOT.rglob("*"):
        if path.is_file():
            try:
                latest = max(latest, path.stat().st_mtime)
            except OSError:
                continue
    value = str(int(latest))
    _STAMP.update(value=value, at=now)
    return value


@app.get("/pages/{page}")
@app.get("/pages/{page}/")
def page_html(page: str) -> HTMLResponse:
    if page not in _PAGE_NAMES:
        raise HTTPException(status_code=404, detail="page not found")
    index = STATIC_ROOT / "pages" / page / "index.html"
    if not index.exists():
        raise HTTPException(status_code=404, detail="page not found")
    stamp = asset_stamp()
    html = _ASSET_LINK_RE.sub(lambda m: f'{m.group(1)}="{m.group(2)}?v={stamp}"', index.read_text("utf-8"))
    return HTMLResponse(html, headers={"Cache-Control": "no-cache, must-revalidate"})


if (STATIC_ROOT / "shared").exists():
    app.mount("/shared", StaticFiles(directory=str(STATIC_ROOT / "shared")), name="shared")
if (STATIC_ROOT / "pages").exists():
    app.mount("/pages", StaticFiles(directory=str(STATIC_ROOT / "pages"), html=True), name="pages")


if __name__ == "__main__":
    import uvicorn

    port = int(os.environ.get("DSH_CANVAS_WORKBENCH_PORT") or os.environ.get("PORT") or "8192")
    uvicorn.run("main:app", host="127.0.0.1", port=port, reload=False)
