"""Clean-Room Packager: validates deliverables and builds dist/BaDuMall_V9.5_CleanRoom.zip."""
from __future__ import annotations

import hashlib
import os
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DIST_DIR = ROOT / "dist"
OUT_ZIP = DIST_DIR / "BaDuMall_V9.5_CleanRoom.zip"

EXCLUDE_DIRS = {
    ".git", ".vs", ".vscode", ".idea", "__pycache__",
    ".pytest_cache", ".venv", "venv", "dist", "exports", "bin", "obj",
}
EXCLUDE_EXTS = {".db", ".db-shm", ".db-wal", ".pyc", ".pyo", ".log"}

REQUIRED_DELIVERABLES = [
    "README.md",
    "requirements.txt",
    ".gitignore",
    "run.py",
    "run_app.bat",
    "run_tests.py",
    "run_tests.bat",
    "reset_db.py",
    "config/appsettings.json",
    "config/appsettings.sample.json",
    "database/schema.sql",
    "database/seed.sql",
    "frontend/index.html",
    "frontend/api_client.js",
    "slides/BaDuMall_ThuyetTrinh.pdf",
    "docs/BaDuMall_Demo.mp4",
    "docs/BaoCao_KhaoSat_PhanTich_ThietKe_BaDuMall_V95.pdf",
    "docs/07_BangDoiChieu_Checklist_20_TieuChi_MI4090.md",
]


def should_include(path: Path) -> bool:
    rel_parts = path.relative_to(ROOT).parts
    if any(part in EXCLUDE_DIRS or part.startswith("TTTM.") for part in rel_parts):
        return False
    if path.suffix.lower() in EXCLUDE_EXTS:
        return False
    return True


def verify_required_deliverables() -> None:
    missing = [rel for rel in REQUIRED_DELIVERABLES if not (ROOT / rel).exists()]
    if missing:
        raise FileNotFoundError(f"Missing required clean-room deliverables: {missing}")


def build_package() -> Path:
    verify_required_deliverables()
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

    sha256 = hashlib.sha256(OUT_ZIP.read_bytes()).hexdigest()
    print(f"[OK] Verified {len(REQUIRED_DELIVERABLES)}/{len(REQUIRED_DELIVERABLES)} required deliverables.")
    print(f"[OK] Created {OUT_ZIP} ({count} files, {OUT_ZIP.stat().st_size:,} bytes)")
    print(f"[OK] SHA-256: {sha256}")
    return OUT_ZIP


if __name__ == "__main__":
    build_package()
