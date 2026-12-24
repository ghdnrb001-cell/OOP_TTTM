"""Pure domain policy for accounts-receivable aging."""
from __future__ import annotations

from datetime import date

from .date_utils import require_date

AGING_LABELS = (
    "Chưa quá hạn (đ)", "1–30 ngày (đ)", "31–60 ngày (đ)",
    "61–90 ngày (đ)", "Trên 90 ngày (đ)",
)


def aging_bucket(due_date: str, as_of_date: str) -> int:
    """Return the bucket index; the due date itself is not past due."""
    due = date.fromisoformat(require_date(due_date, "Hạn thanh toán"))
    as_of = date.fromisoformat(require_date(as_of_date, "Ngày đối chiếu"))
    days = (as_of - due).days
    for index, upper in enumerate((0, 30, 60, 90)):
        if days <= upper:
            return index
    return 4
