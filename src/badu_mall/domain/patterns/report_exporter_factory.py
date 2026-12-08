"""[GoF Creational - Factory Method Pattern] Report Exporter Factory.

Roles:
- Product: IReportExporter
- Creator / ConcreteCreator: ReportExporterFactory (extensible registry without modifying ReportService)
"""
from __future__ import annotations

from typing import Callable

from ..exceptions import ValidationException
from ..interfaces import IReportExporter, IReportExporterFactory


class ReportExporterFactory(IReportExporterFactory):
    """Creates concrete IReportExporter instances by format key (xlsx, pdf, csv)."""

    def __init__(self) -> None:
        self._creators: dict[str, Callable[[], IReportExporter]] = {}

    def register(self, format_name: str, creator: Callable[[], IReportExporter]) -> None:
        self._creators[format_name.strip().lower()] = creator

    def create(self, format_name: str) -> IReportExporter:
        key = (format_name or "").strip().lower()
        creator = self._creators.get(key)
        if not creator:
            raise ValidationException(f"Định dạng xuất '{format_name}' không được hỗ trợ.")
        return creator()

    def supported_formats(self) -> tuple[str, ...]:
        return tuple(self._creators.keys())
