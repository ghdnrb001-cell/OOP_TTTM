"""SQLite Connection Factory and ACID UnitOfWork."""
from __future__ import annotations

import sqlite3
import threading
from pathlib import Path
from typing import Any

from ..domain.exceptions import DataAccessException
from ..domain.interfaces import IUnitOfWork


class DatabaseManager:
    """Manages SQLite connections with foreign keys enabled and schema bootstrapping."""

    def __init__(self, db_path: str | Path, schema_path: str | Path | None = None) -> None:
        self._db_path = Path(db_path)
        self._schema_path = Path(schema_path) if schema_path else None
        self._conn: sqlite3.Connection | None = None
        self._lock = threading.RLock()

    @property
    def lock(self) -> threading.RLock:
        return self._lock

    def get_connection(self) -> sqlite3.Connection:
        if self._conn is None:
            if str(self._db_path) != ":memory:":
                self._db_path.parent.mkdir(parents=True, exist_ok=True)
            conn = sqlite3.connect(str(self._db_path), check_same_thread=False, isolation_level=None)
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA foreign_keys = ON;")
            self._conn = conn
        return self._conn

    def ensure_schema(self) -> None:
        if self._schema_path and self._schema_path.exists():
            sql = self._schema_path.read_text(encoding="utf-8")
            conn = self.get_connection()
            conn.executescript(sql)
            conn.execute("PRAGMA foreign_keys = ON;")

    def close(self) -> None:
        if self._conn is not None:
            self._conn.close()
            self._conn = None


class SqliteUnitOfWork(IUnitOfWork):
    """Explicit ACID transaction boundary (BEGIN / COMMIT / ROLLBACK)."""

    def __init__(self, db_manager: DatabaseManager) -> None:
        self._db = db_manager
        self._depth = 0
        self._committed = False

    def __enter__(self) -> SqliteUnitOfWork:
        self._db.lock.acquire()
        try:
            conn = self._db.get_connection()
            if self._depth == 0:
                self._committed = False
                try:
                    conn.execute("BEGIN IMMEDIATE;")
                except sqlite3.Error as exc:
                    raise DataAccessException(f"Không thể bắt đầu giao dịch CSDL: {exc}") from exc
            self._depth += 1
            return self
        except Exception:
            self._db.lock.release()
            raise

    def commit(self) -> None:
        if self._depth == 1:
            try:
                self._db.get_connection().execute("COMMIT;")
                self._committed = True
            except sqlite3.Error as exc:
                raise DataAccessException(f"Lỗi xác nhận giao dịch CSDL: {exc}") from exc

    def rollback(self) -> None:
        conn = self._db.get_connection()
        if conn.in_transaction:
            conn.execute("ROLLBACK;")

    def __exit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
        try:
            self._depth = max(0, self._depth - 1)
            if self._depth == 0 and not self._committed:
                self.rollback()
        finally:
            self._db.lock.release()
