"""Single source of truth for runtime paths.

All user data lives under DATA_HOME (default ~/.dsh/canvas-workbench),
overridable via DSH_CANVAS_WORKBENCH_HOME. Zero references to any external repo.
"""
from __future__ import annotations

import os
from pathlib import Path

SERVER_DIR = Path(__file__).resolve().parent.parent
STATIC_DIR = SERVER_DIR / "static"
DATA_DIR_BUNDLED = SERVER_DIR / "data"


def data_home() -> Path:
    env = os.environ.get("DSH_CANVAS_WORKBENCH_HOME", "").strip()
    root = Path(env).expanduser().resolve() if env else (Path.home() / ".dsh" / "canvas-workbench")
    root.mkdir(parents=True, exist_ok=True)
    return root


def db_path() -> Path:
    return data_home() / "workbench.sqlite3"


def blobs_dir() -> Path:
    d = data_home() / "blobs"
    d.mkdir(parents=True, exist_ok=True)
    return d


def thumbs_dir() -> Path:
    d = data_home() / "thumbs"
    d.mkdir(parents=True, exist_ok=True)
    return d


def tmp_dir() -> Path:
    d = data_home() / "tmp"
    d.mkdir(parents=True, exist_ok=True)
    return d


def exports_dir() -> Path:
    d = data_home() / "exports"
    d.mkdir(parents=True, exist_ok=True)
    return d


def catalog_path() -> Path:
    return DATA_DIR_BUNDLED / "catalog.json"


def catalog_images_dir() -> Path:
    """Local mirror of the handraw-style preview images.

    The previews (370 styles + 170 layouts + 36 colors) are not shipped in the
    package, so they are downloaded once into the data home on first run.
    """
    d = data_home() / "catalog-images"
    d.mkdir(parents=True, exist_ok=True)
    return d


def static_dir() -> Path:
    return STATIC_DIR
