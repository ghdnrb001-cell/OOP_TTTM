"""[GoF Structural - Decorator Pattern] Audited Report Exporter Decorator.

Roles:
- Component: IReportExporter
- ConcreteComponent: ExcelReportExporter, PdfReportExporter, CsvReportExporter
- ConcreteDecorator: AuditedReportExporterDecorator
  Wraps any IReportExporter to emit a DomainEvent audit trail upon export
  without modifying ReportService or any ConcreteExporter (OCP + SRP).
"""
from __future__ import annotations

from typing import Any, Sequence

from ..interfaces import DomainEvent, INotificationSubject, IReportExporter


class AuditedReportExporterDecorator(IReportExporter):
    """[GoF Structural - Decorator] Decorates an IReportExporter with audit event emission."""

    def __init__(
        self,
        wrapped: IReportExporter,
        event_bus: INotificationSubject,
        actor: str = "system",
    ) -> None:
        self._wrapped = wrapped
        self._event_bus = event_bus
        self._actor = actor

    @property
    def wrapped(self) -> IReportExporter:
        return self._wrapped

    @property
    def content_type(self) -> str:
        return self._wrapped.content_type

    @property
    def file_extension(self) -> str:
        return self._wrapped.file_extension

    def export(
        self,
        title: str,
        headers: Sequence[str],
        rows: Sequence[Sequence[Any]],
        metadata: Sequence[tuple[str, str]],
    ) -> bytes:
        payload = self._wrapped.export(title, headers, rows, metadata)
        self._event_bus.notify(
            DomainEvent(
                event_type="REPORT_EXPORTED",
                actor=self._actor,
                message=f"Xuất báo cáo '{title}' (.{self.file_extension}, {len(rows)} dòng, {len(payload):,} bytes)",
                ref_id=self.file_extension,
            )
        )
        return payload
