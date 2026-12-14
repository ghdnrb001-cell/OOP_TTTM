"""Clean-Room Packager: builds dist/BaDuMall_V9.5_CleanRoom.zip ready for grading."""
from __future__ import annotations

import os
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DIST_DIR = ROOT / "dist"
OUT_ZIP = DIST_DIR / "BaDuMall_V9.5_CleanRoom.zip"

EXCLUDE_DIRS = {".git", ".vs", ".vscode", ".idea", "__pycache__", ".pytest_cache", ".venv", "venv", "dist", "exports", "bin", "obj"}
EXCLUDE_EXTS = {".db", ".db-shm", ".db-wal", ".pyc", ".pyo", ".log"}


def should_include(path: Path) -> bool:
    rel_parts = path.relative_to(ROOT).parts
    if any(part in EXCLUDE_DIRS or part.startswith("TTTM.") for part in rel_parts):
        return False
    if path.suffix.lower() in EXCLUDE_EXTS:
        return False
    return True


def build_package() -> Path:
    DIST_DIR.mkdir(parents=True, exist_ok=True)
    if OUT_ZIP.exists():
        OUT_ZIP.unlink()
    count = 0
    with zipfile.ZipFile(OUT_ZIP, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for dirpath, dirnames, filenames in os.walk(ROOT):
            cur = Path(dirpath)
            dirnames[:] = sorted(
                d for d in dirnames
                if d not in EXCLUDE_DIRS and not d.startswith("TTTM.")
            )
            for fname in sorted(filenames):
                fpath = cur / fname
                if should_include(fpath):
                    rel = fpath.relative_to(ROOT)
                    zf.write(fpath, arcname=str(Path("BaDuMall_V9.5") / rel))
                    count += 1
    print(f"Created {OUT_ZIP} ({count} files, {OUT_ZIP.stat().st_size:,} bytes)")
    return OUT_ZIP


if __name__ == "__main__":
    build_package()
