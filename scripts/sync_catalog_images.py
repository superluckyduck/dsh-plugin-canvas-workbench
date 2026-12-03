"""Pre-download the Panel catalog preview images (styles / layouts / colors).

The workbench refills these previews in the background on its own, so this
script is only needed when you want them ready before the first launch — e.g.
building an offline machine image, or pre-seeding a fresh profile.

    python scripts/sync_catalog_images.py             # only what is missing
    python scripts/sync_catalog_images.py --force     # re-download everything
    python scripts/sync_catalog_images.py --check     # report, download nothing

Images land in ``$DSH_CANVAS_WORKBENCH_HOME/catalog-images`` (default
``~/.dsh/canvas-workbench/catalog-images``) and are never bundled in the package.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "server"))

from core.paths import catalog_images_dir  # noqa: E402
from services import catalog_images_svc  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description="Download Panel catalog preview images")
    ap.add_argument("--force", action="store_true", help="re-download existing files")
    ap.add_argument("--check", action="store_true", help="report progress only")
    ap.add_argument("--workers", type=int, default=6, help="parallel downloads (default 6)")
    args = ap.parse_args()

    first = catalog_images_svc.progress()
    print(f"target dir : {catalog_images_dir()}")
    print(f"source     : {first['source']}")
    print(f"before     : {first['have']}/{first['total']} downloaded, {first['missing']} missing")

    if args.check:
        return 0

    if not args.force and first["missing"] == 0:
        print("nothing to do")
        return 0

    print("downloading ...")
    done = catalog_images_svc.sync_missing(workers=args.workers, force=args.force)
    print(f"after      : {done['have']}/{done['total']} downloaded, {done['missing']} missing")
    if done["failed"]:
        print(f"failed     : {done['failed']}  last error: {done['last_error']}")
        print("re-run the same command to retry the failures")
        return 1
    print("all previews are in place")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
