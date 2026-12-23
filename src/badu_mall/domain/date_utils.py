"""Pure domain date and validation utilities."""
from __future__ import annotations

import calendar
import re
from datetime import date

from .exceptions import ValidationException

_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_MONTH_RE = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")
_EMAIL_RE = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
_CONTROL_SINGLE = re.compile(r"[\x00-\x1f\x7f]")
_CONTROL_MULTI = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def is_valid_date(value: str) -> bool:
    if not isinstance(value, str) or not _DATE_RE.match(value):
        return False
    try:
        date.fromisoformat(value)
        return True
    except ValueError:
        return False


def is_valid_month(value: str) -> bool:
    return isinstance(value, str) and bool(_MONTH_RE.match(value))


def require_date(value: str, label: str, field: str | None = None) -> str:
    if not is_valid_date(value):
        raise ValidationException(f"{label} phải là ngày hợp lệ (YYYY-MM-DD).", field=field)
    return value


def require_date_range(start: str, end: str) -> tuple[str, str]:
    require_date(start, "Ngày bắt đầu", "start")
    require_date(end, "Ngày kết thúc", "end")
    if start > end:
        raise ValidationException("Ngày bắt đầu phải trước hoặc bằng ngày kết thúc.", field="end")
    return start, end


def require_text(
    value: str | None,
    label: str,
    max_len: int = 100,
    optional: bool = False,
    multiline: bool = False,
    field: str | None = None,
) -> str:
    text = (value or "").strip()
    if not optional and not text:
        raise ValidationException(f"{label} không được để trống.", field=field)
    if len(text) > max_len:
        raise ValidationException(f"{label} tối đa {max_len} ký tự.", field=field)
    pattern = _CONTROL_MULTI if multiline else _CONTROL_SINGLE
    if pattern.search(text):
        raise ValidationException(f"{label} có ký tự điều khiển không hợp lệ.", field=field)
    return text


def require_email(value: str | None, field: str | None = None) -> str:
    email = require_text(value, "Email", max_len=254, field=field)
    if not _EMAIL_RE.match(email):
        raise ValidationException("Email không hợp lệ.", field=field)
    return email


def month_end(month: str) -> str:
    if not is_valid_month(month):
        raise ValidationException("Kỳ phải có định dạng YYYY-MM hợp lệ.")
    year, mon = map(int, month.split("-"))
    last_day = calendar.monthrange(year, mon)[1]
    return f"{year:04d}-{mon:02d}-{last_day:02d}"


def next_month(month: str) -> str:
    if not is_valid_month(month):
        raise ValidationException("Kỳ không hợp lệ.")
    year, mon = map(int, month.split("-"))
    if mon == 12:
        return f"{year + 1:04d}-01"
    return f"{year:04d}-{mon + 1:02d}"


def term_end(start: str, months: int) -> str:
    require_date(start, "Ngày bắt đầu")
    d = date.fromisoformat(start)
    total_months = d.year * 12 + (d.month - 1) + months
    target_year = total_months // 12
    target_month = total_months % 12 + 1
    last_day = calendar.monthrange(target_year, target_month)[1]
    day = min(d.day, last_day)
    target = date(target_year, target_month, day)
    if d.day <= last_day:
        from datetime import timedelta

        target = target - timedelta(days=1)
    return target.isoformat()


def months_between(start: str, end: str) -> list[str]:
    require_date_range(start, end)
    result: list[str] = []
    cur = start[:7]
    end_m = end[:7]
    while cur <= end_m:
        result.append(cur)
        if len(result) > 1200:
            raise ValidationException("Khoảng thời hạn hợp đồng quá dài.")
        cur = next_month(cur)
    return result


def days_between_inclusive(d_from: str, d_to: str) -> int:
    a = date.fromisoformat(d_from)
    b = date.fromisoformat(d_to)
    return (b - a).days + 1


def next_prefixed_id(prefix: str, existing_ids: list[str]) -> str:
    """Generate the next sequential prefixed ID (DRY helper shared across BLL services)."""
    max_n = 0
    for item in existing_ids:
        digits = "".join(ch for ch in item if ch.isdigit())
        if digits:
            max_n = max(max_n, int(digits))
    return f"{prefix}{max_n + 1:03d}"
