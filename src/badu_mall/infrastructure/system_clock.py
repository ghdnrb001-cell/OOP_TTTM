"""Concrete IClock implementation using configured business reference date."""
from __future__ import annotations

from datetime import datetime, timezone

from ..domain.interfaces import IClock


class DemoBusinessClock(IClock):
    def __init__(self, as_of_date: str = "2026-11-30") -> None:
        self._as_of_date = as_of_date

    def today_iso(self) -> str:
        return self._as_of_date

    def now_display(self) -> str:
        return datetime.now().strftime("%H:%M:%S %d/%m/%Y")

    def now_iso(self) -> str:
        return datetime.now(timezone.utc).isoformat()
