"""[Cross-Module TV1+TV2 - BLL] Analytics Reports (BC1..BC6) & Export Service."""
from __future__ import annotations

from collections import defaultdict
from datetime import date, timedelta

from ..domain.date_utils import months_between, require_date, require_date_range
from ..domain.debt_aging import AGING_LABELS, aging_bucket
from ..domain.enums import InvoiceStatus, LeaseStatus, MeterReadingKind
from ..domain.exceptions import ValidationException
from ..domain.interfaces import IInvoiceReceiptRepository, IClock, ILeaseRepository, IMeterRepository, IReportExporterFactory, ISpaceRepository, ITenantRepository
from .dto import ExportedFileDTO, ReportResultDTO
from .security import ActorContext, AuthGuard

REPORT_NAMES = {
    "BC1": "Tỷ lệ lấp đầy",
    "BC2": "Hợp đồng đến hạn",
    "BC3": "Tiêu thụ điện nước",
    "BC4": "Công nợ",
    "BC5": "Phí & thực thu",
    "BC6": "Tuổi nợ",
}


class ReportService:
    """Computes cross-module reports BC1..BC6 directly from domain repositories."""

    def __init__(
        self,
        space_repo: ISpaceRepository,
        tenant_repo: ITenantRepository,
        lease_repo: ILeaseRepository,
        meter_repo: IMeterRepository,
        billing_repo: IInvoiceReceiptRepository,
        clock: IClock,
        exporter_factory: IReportExporterFactory,
    ) -> None:
        self._space_repo = space_repo
        self._tenant_repo = tenant_repo
        self._lease_repo = lease_repo
        self._meter_repo = meter_repo
        self._billing_repo = billing_repo
        self._clock = clock
        self._exporter_factory = exporter_factory

    def generate(
        self,
        actor: ActorContext,
        code: str,
        from_date: str = "2026-09-01",
        to_date: str = "2026-11-30",
        at_date: str = "2026-11-30",
        floor: int = 0,
        tenant_id: str = "",
    ) -> ReportResultDTO:
        AuthGuard.require_staff_module(actor, "reports")
        if code == "BC6":
            AuthGuard.require_roles(actor, "admin", "manager", "bill")
        if code not in REPORT_NAMES:
            raise ValidationException("Mã báo cáo không hợp lệ.")
        require_date(at_date, "Ngày đối chiếu")
        if code not in ("BC1", "BC2", "BC6"):
            require_date_range(from_date, to_date)
            if from_date > at_date:
                raise ValidationException("Từ ngày không được sau ngày đối chiếu.")

        spaces = self._space_repo.list_spaces()
        space_map = {s.id: s for s in spaces}
        tenants = {t.id: t.name for t in self._tenant_repo.list_tenants()}
        leases = self._lease_repo.list_leases()
        lease_map = {l.id: l for l in leases}
        receipts = [r for r in self._billing_repo.list_receipts() if not r.voided]
        invoices = [i for i in self._billing_repo.list_invoices() if i.status != InvoiceStatus.CANCELLED]

        def inv_matches(inv) -> bool:
            sp = space_map.get(inv.space)
            return (not floor or (sp and sp.floor == floor)) and (not tenant_id or inv.tenant == tenant_id)

        def in_range(d: str) -> bool:
            return bool(d) and from_date <= d <= to_date and d <= at_date

        paid_by_invoice: dict[str, int] = defaultdict(int)
        for receipt in receipts:
            if receipt.date <= at_date:
                for allocation in receipt.allocations:
                    paid_by_invoice[allocation.invoice_id] += allocation.amount

        if code == "BC1":
            headers = ["Tầng", "Gian khả dụng", "Gian đã nhận", "Diện tích khả dụng (m²)", "Diện tích đã nhận (m²)", "Tỷ lệ diện tích (%)"]
            rows = []
            for f in range(1, 6):
                if floor and f != floor:
                    continue
                eligible = [s for s in spaces if s.floor == f and not s.off]
                occupied = [
                    s for s in eligible
                    if any(
                        l.received and l.received <= at_date and (not l.returned or l.returned > at_date)
                        and any(it.space == s.id for it in l.items)
                        and (not tenant_id or l.tenant == tenant_id)
                        for l in leases
                    )
                ]
                total_area = sum(s.area for s in eligible)
                used_area = sum(s.area for s in occupied)
                pct = round(used_area / total_area * 10000) / 100 if total_area else 0
                rows.append([f"Tầng {f}", len(eligible), len(occupied), total_area, used_area, pct])
            note = "Lấp đầy căn cứ ngày nhận/trả thực tế trên diện tích khả dụng."
        elif code == "BC2":
            headers = ["Hợp đồng", "Khách thuê", "Ngày kết thúc", "Trạng thái", "Cọc đang giữ (đ)"]
            limit = (date.fromisoformat(at_date) + timedelta(days=30)).isoformat()
            rows = []
            for l in leases:
                if l.status in (LeaseStatus.ACTIVE, LeaseStatus.SIGNED, LeaseStatus.CLOSING) and l.end <= limit:
                    if tenant_id and l.tenant != tenant_id:
                        continue
                    if floor and not any(space_map.get(it.space) and space_map[it.space].floor == floor for it in l.items):
                        continue
                    rows.append([l.id, tenants.get(l.tenant, l.tenant), l.end, l.status.value, l.deposit])
            note = "Hợp đồng đang hiệu lực/chờ thanh lý đã quá hạn hoặc kết thúc trong 30 ngày sau ngày đối chiếu."
        elif code == "BC3":
            headers = ["Tháng ghi chỉ số", "Điện (kWh)", "Nước (m³)", "Số lượt ghi chỉ số"]
            end_bound = min(to_date, at_date)
            months = months_between(from_date, end_bound) if from_date <= end_bound else []
            readings = self._meter_repo.list_readings()
            rows = []
            for m in months:
                matched = [
                    r for r in readings
                    if r.date[:7] == m
                    and r.kind != MeterReadingKind.OPEN
                    and in_range(r.date)
                    and (not floor or (space_map.get(r.space) and space_map[r.space].floor == floor))
                    and (not tenant_id or (lease_map.get(r.lease) and lease_map[r.lease].tenant == tenant_id))
                ]
                rows.append([m, sum(r.electric_consumed() for r in matched), sum(r.water_consumed() for r in matched), len(matched)])
            note = "Cộng chênh lệch chỉ số theo ngày ghi thực tế (không cộng bản ghi OPEN)."
        elif code == "BC4":
            headers = ["Khách thuê", "Hóa đơn", "Gian", "Hạn trả", "Tổng phải thu (đ)", "Đã thu đến ngày chọn (đ)", "Còn nợ (đ)", "Tình trạng"]
            rows = []
            for inv in invoices:
                if inv.issued <= at_date and inv_matches(inv) and in_range(inv.issued):
                    paid = paid_by_invoice[inv.id]
                    total_amt = inv.total_amount()
                    remaining = max(0, total_amt - paid)
                    status_lbl = "Đã thu đủ" if remaining == 0 else ("Quá hạn" if inv.due < at_date else "Trong hạn")
                    rows.append([tenants.get(inv.tenant, inv.tenant), inv.id, inv.space, inv.due, total_amt, paid, remaining, status_lbl])
            note = "Công nợ = hóa đơn hợp lệ đã phát hành − phân bổ phiếu thu hợp lệ có ngày thu ≤ ngày đối chiếu."
        elif code == "BC6":
            headers = ["Khách thuê", *AGING_LABELS, "Tổng nợ (đ)"]
            buckets: dict[str, list[int]] = defaultdict(lambda: [0] * 5)
            for inv in invoices:
                if inv.issued > at_date or not inv_matches(inv):
                    continue
                debt = max(0, inv.total_amount() - paid_by_invoice[inv.id])
                if not debt:
                    continue
                bucket = aging_bucket(inv.due, at_date)
                buckets[inv.tenant][bucket] += debt
            rows = [[tenants.get(tid, tid), *amounts, sum(amounts)]
                    for tid, amounts in sorted(buckets.items(), key=lambda pair: (tenants.get(pair[0], pair[0]), pair[0]))]
            note = "Tuổi nợ tính từ hạn thanh toán đến ngày đối chiếu; chỉ gồm hóa đơn và phiếu thu hiện còn hiệu lực."
        else:
            headers = ["Tháng phát hành / thu", "Phí trước VAT (đ)", "VAT (đ)", "Tổng phí phát hành (đ)", "Thực thu theo ngày thu (đ)"]
            end_bound = min(to_date, at_date)
            months = months_between(from_date, end_bound) if from_date <= end_bound else []
            matched_invoices = {i.id: i for i in invoices if inv_matches(i)}
            totals: dict[str, list[int]] = defaultdict(lambda: [0, 0, 0, 0])
            for inv in matched_invoices.values():
                if in_range(inv.issued):
                    bucket = totals[inv.issued[:7]]
                    bucket[0] += inv.subtotal()
                    bucket[1] += inv.vat_amount()
                    bucket[2] += inv.total_amount()
            for receipt in receipts:
                if in_range(receipt.date):
                    totals[receipt.date[:7]][3] += sum(
                        al.amount for al in receipt.allocations if al.invoice_id in matched_invoices
                    )
            rows = [[month, *totals[month]] for month in months]
            note = "Phí nhóm theo tháng phát hành; thực thu theo tháng nhận tiền thực tế."

        return ReportResultDTO(
            code=code,
            title=f"{code} · {REPORT_NAMES[code]}",
            headers=headers,
            rows=rows,
            note=note,
            from_date=from_date,
            to_date=to_date,
            as_of_date=at_date,
        )

    def export_report(
        self,
        actor: ActorContext,
        code: str,
        fmt: str,
        from_date: str = "2026-09-01",
        to_date: str = "2026-11-30",
        at_date: str = "2026-11-30",
        floor: int = 0,
        tenant_id: str = "",
    ) -> ExportedFileDTO:
        report = self.generate(actor, code, from_date, to_date, at_date, floor, tenant_id)
        exporter = self._exporter_factory.create(fmt)
        tenant_label = "Tất cả"
        if tenant_id:
            t = self._tenant_repo.get_tenant(tenant_id)
            tenant_label = t.name if t else tenant_id
        metadata = [
            ("Báo cáo", report.title),
            ("Đơn vị", "BaDu Mall Management System"),
            ("Ngày xuất", self._clock.today_iso()),
            ("Khoảng ngày", f"{report.from_date} -> {report.to_date}" if code not in ("BC1", "BC2") else "Không áp dụng"),
            ("Ngày đối chiếu", report.as_of_date),
            ("Tầng", f"Tầng {floor}" if floor else "Tất cả"),
            ("Khách thuê", tenant_label),
            ("Ghi chú", report.note),
        ]
        content = exporter.export(report.title, report.headers, report.rows, metadata)
        return ExportedFileDTO(
            filename=f"{report.code}_BaDu.{exporter.file_extension}",
            content_type=exporter.content_type,
            content=content,
        )
