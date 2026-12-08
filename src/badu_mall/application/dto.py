"""Immutable DTOs for Application Layer inputs and report outputs."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class ReportResultDTO:
    code: str
    title: str
    headers: list[str]
    rows: list[list[Any]]
    note: str
    from_date: str
    to_date: str
    as_of_date: str


@dataclass(frozen=True)
class ExportedFileDTO:
    filename: str
    content_type: str
    content: bytes


@dataclass(frozen=True)
class AuthSessionDTO:
    token: str
    role: str
    username: str
    display_name: str
    tenant_id: str | None = None
    technician_name: str = ""
