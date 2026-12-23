"""Create a ZIP archive quickly with the Python standard library.

Usage:
    python scripts/make_zip.py <source-dir> <output.zip> [--base-name NAME]

When --base-name is given, every entry is placed under NAME/ (for example
"MotoShop/app/manage.py"). Empty folders are preserved.
"""

from __future__ import annotations

import argparse
import os
import sys
import zipfile
from pathlib import Path


def build_zip(source: Path, destination: Path, base_name: str = ""):
    source = source.resolve()
    if not source.is_dir():
        raise SystemExit(f"Source folder not found: {source}")
    destination = destination.resolve()
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists():
        destination.unlink()
    prefix = base_name.strip("/")

    def arc_for(relative):
        parts = [part for part in Path(relative).parts if part not in (".", "")]
        if prefix:
            parts = [prefix] + parts
        return "/".join(parts)

    count = 0
    with zipfile.ZipFile(destination, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
        for root, dirs, files in os.walk(source):
            dirs.sort()
            files.sort()
            root_path = Path(root)
            rel_root = root_path.relative_to(source)
            # Add an explicit entry for every folder (keeps empty folders too).
            for directory in dirs:
                folder_rel = rel_root / directory
                info = zipfile.ZipInfo(arc_for(folder_rel).rstrip("/") + "/")
                info.external_attr = (0o40775 << 16) | 0x10
                archive.writestr(info, b"")
                count += 1
            for name in files:
                full = root_path / name
                arcname = arc_for(rel_root / name)
                archive.write(full, arcname)
                count += 1
    return count


def main(argv=None):
    parser = argparse.ArgumentParser(description="Create a ZIP archive.")
    parser.add_argument("source")
    parser.add_argument("destination")
    parser.add_argument("--base-name", default="")
    args = parser.parse_args(argv)
    count = build_zip(Path(args.source), Path(args.destination), args.base_name)
    print(f"ZIP created: {args.destination} ({count} entries)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
