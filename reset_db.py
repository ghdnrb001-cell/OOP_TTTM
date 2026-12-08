"""One-click Clean-Room database initialization & re-seed script."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from badu_mall.application.security import PasswordHasher
from badu_mall.infrastructure.config import AppSettings
from badu_mall.infrastructure.db_connection import DatabaseManager
from badu_mall.infrastructure.seed_loader import seed_database_if_empty


def main() -> None:
    settings = AppSettings.load()
    db = DatabaseManager(settings.db_path, settings.schema_path)
    db.ensure_schema()
    hasher = PasswordHasher(settings.pbkdf2_iterations)
    seed_database_if_empty(db, hasher, force=True)
    conn = db.get_connection()
    spaces = conn.execute("SELECT COUNT(*) FROM spaces").fetchone()[0]
    leases = conn.execute("SELECT COUNT(*) FROM leases").fetchone()[0]
    invoices = conn.execute("SELECT COUNT(*) FROM invoices").fetchone()[0]
    db.close()
    print(f"DB ready at {settings.db_path}: {spaces} spaces, {leases} leases, {invoices} invoices.")


if __name__ == "__main__":
    main()
