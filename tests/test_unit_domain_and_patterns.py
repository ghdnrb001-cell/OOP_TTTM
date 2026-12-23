"""Unit Tests (AAA, EP/BVA, Exceptions, Invariants, Cross-Module LSP & 5 GoF Patterns / 3 Groups) — 0 DB required."""
from __future__ import annotations

import unittest

from badu_mall.domain.entities_billing import Invoice, InvoiceLine, PaymentClaim, Receipt, ReceiptAllocation, ServiceRateConfig
from badu_mall.domain.entities_leasing import CommercialSubmission, Lease, LeaseItem, LeaseRequest, RenewalRequest, Space, Tenant
from badu_mall.domain.enums import InvoiceStatus, LeaseStatus, SpaceKind
from badu_mall.domain.exceptions import (
    BaduException,
    ConflictException,
    DataAccessException,
    NotFoundException,
    StateTransitionException,
    UnauthorizedRoleException,
    ValidationException,
)
from badu_mall.domain.interfaces import DomainEvent, IPricingStrategy, IReportExporter
from badu_mall.domain.patterns.lease_state import LeaseStateFactory
from badu_mall.domain.patterns.notification_observer import AuditLogObserver, DomainEventBus
from badu_mall.domain.patterns.pricing_strategy import (
    EarlyBirdPricingStrategy,
    LongTermPricingStrategy,
    PricingStrategyRegistry,
    StandardPricingStrategy,
    TieredElectricRateStrategy,
)
from badu_mall.domain.patterns.report_exporter_decorator import AuditedReportExporterDecorator
from badu_mall.domain.patterns.report_exporter_factory import ReportExporterFactory
from badu_mall.infrastructure.exporters import CsvReportExporter, ExcelReportExporter, PdfReportExporter
from tests.fakes import FakeClock, FakeOperationsRepository, SpyNotificationObserver


class TestDomainInvariantsAndPatterns(unittest.TestCase):
    def test_01_space_rejects_non_positive_area_bva(self) -> None:
        # Arrange / Act / Assert
        with self.assertRaises(ValidationException):
            Space("A101", 1, "A", SpaceKind.RETAIL, 0, 100000)

    def test_02_tenant_rejects_invalid_tax_code_ep(self) -> None:
        # Arrange / Act / Assert
        with self.assertRaises(ValidationException):
            Tenant("K1", "Mộc Coffee", "12345", "Ẩm thực", "moc@example.test")

    def test_03_lease_items_returns_immutable_tuple_protecting_invariant(self) -> None:
        # Arrange
        lease = Lease("HD001", "K1", "2026-11-01", "2026-11-30", [LeaseItem("A101", 100, 10000000)])
        # Act
        items = lease.items
        # Assert
        self.assertIsInstance(items, tuple)
        self.assertFalse(hasattr(items, "append"))

    def test_04_early_bird_strategy_boundary_12_months_valid_vs_13_months_rejected(self) -> None:
        # Arrange
        strategy = EarlyBirdPricingStrategy()
        space = Space("A101", 1, "A", SpaceKind.RETAIL, 100, 100000)
        # Act & Assert (exact 12-month boundary passes)
        strategy.validate_term("2026-01-01", "2026-12-31")
        self.assertEqual(strategy.compute_monthly_rent(space), 9_000_000)
        # Act & Assert (1 day over 12 months fails)
        with self.assertRaises(ValidationException):
            strategy.validate_term("2026-01-01", "2027-01-01")

    def test_05_long_term_strategy_boundary_36_months_rejected_vs_37_months_valid(self) -> None:
        # Arrange
        strategy = LongTermPricingStrategy()
        space = Space("A101", 1, "A", SpaceKind.RETAIL, 100, 100000)
        # Act & Assert (exact 36 months fails; requires > 36)
        with self.assertRaises(ValidationException):
            strategy.validate_term("2026-01-01", "2028-12-31")
        # Act & Assert (1 day over 36 months passes with -15%)
        strategy.validate_term("2026-01-01", "2029-01-01")
        self.assertEqual(strategy.compute_monthly_rent(space), 8_500_000)

    def test_06_pricing_registry_ocp_extension_without_modifying_existing_code(self) -> None:
        # Arrange: define a new ConcreteStrategy at runtime (OCP test)
        class Holiday20OffStrategy(IPricingStrategy):
            @property
            def code(self) -> str:
                return "holiday20"

            @property
            def label(self) -> str:
                return "Khuyến mãi lễ -20%"

            def validate_term(self, start_date: str, end_date: str) -> None:
                return None

            def compute_monthly_rent(self, space: Space) -> int:
                return round(space.rate * space.area * 0.8)

        registry = PricingStrategyRegistry()
        registry.register("holiday20", lambda _=None: Holiday20OffStrategy())
        space = Space("A101", 1, "A", SpaceKind.RETAIL, 50, 100000)
        # Act
        resolved = registry.resolve("holiday20")
        # Assert
        self.assertEqual(resolved.compute_monthly_rent(space), 4_000_000)

    def test_07_tiered_electric_strategy_computes_tier1_and_tier2_accurately(self) -> None:
        # Arrange
        strategy = TieredElectricRateStrategy()
        rates = ServiceRateConfig(e1=2000, e2=2500, threshold=100, water=20000, common=10000, tax=0.1)
        # Act: 150 kWh = 100*2000 + 50*2500
        lines = strategy.build_utility_lines(kwh=150, water_m3=5, area_m2=100, rates=rates)
        # Assert
        self.assertEqual(lines, [("Điện bậc 1", 100, 2000), ("Điện bậc 2", 50, 2500), ("Nước", 5, 20000), ("Phí chung (theo tháng)", 100, 10000)])

    def test_08_lease_state_pattern_blocks_unauthorized_and_illegal_transitions(self) -> None:
        # Arrange
        lease = Lease("HD900", "K1", "2026-01-01", "2026-12-31", [LeaseItem("A101", 100, 50000000)])  # 600M > 500M threshold
        # Act & Assert: submit by lease -> PendingApproval
        next_st = LeaseStateFactory.for_lease(lease).submit_or_sign(lease, role="lease", has_overlap=False)
        self.assertEqual(next_st, LeaseStatus.PENDING_APPROVAL)
        # Act & Assert: lease cannot approve (only manager/admin)
        with self.assertRaises(UnauthorizedRoleException):
            LeaseStateFactory.for_lease(lease).approve(lease, role="lease", has_overlap=False)
        # Act & Assert: manager approves -> Approved
        approved_st = LeaseStateFactory.for_lease(lease).approve(lease, role="manager", has_overlap=False)
        self.assertEqual(approved_st, LeaseStatus.APPROVED)
        # Act & Assert: cannot approve twice
        with self.assertRaises(StateTransitionException):
            LeaseStateFactory.for_lease(lease).approve(lease, role="manager", has_overlap=False)

    def test_09_invoice_total_and_cancel_blocked_when_paid(self) -> None:
        # Arrange
        inv = Invoice("INV1", "HD1", "A101", "K1", "2026-11", "2026-11-30", "2026-12-10", [InvoiceLine("Thuê", 1, 10_000_000)], discount=0, tax=0.1)
        # Act & Assert
        self.assertEqual(inv.subtotal(), 10_000_000)
        self.assertEqual(inv.vat_amount(), 1_000_000)
        self.assertEqual(inv.total_amount(), 11_000_000)
        with self.assertRaises(ConflictException):
            inv.cancel(total_paid=1000, reason="Thử hủy")

    def test_10_receipt_rejects_duplicate_invoice_allocation(self) -> None:
        # Arrange / Act / Assert
        with self.assertRaises(ValidationException):
            Receipt("PT1", "K1", "2026-11-30", "Tiền mặt", [ReceiptAllocation("INV1", 1000), ReceiptAllocation("INV1", 2000)])

    def test_11_observer_pattern_notifies_and_detaches_cleanly(self) -> None:
        # Arrange
        bus = DomainEventBus()
        spy = SpyNotificationObserver()
        audit_obs = AuditLogObserver(FakeOperationsRepository(), FakeClock())
        bus.attach(spy)
        bus.attach(audit_obs)
        # Act
        bus.notify(DomainEvent("TEST", "admin", "Sự kiện thử nghiệm", "REF1"))
        bus.detach(spy)
        bus.notify(DomainEvent("TEST2", "admin", "Sự kiện 2", "REF2"))
        # Assert
        self.assertEqual(len(spy.events), 1)
        self.assertEqual(spy.events[0].ref_id, "REF1")

    def test_12_factory_method_creates_exporters_and_rejects_unknown(self) -> None:
        # Arrange
        factory = ReportExporterFactory()
        factory.register("xlsx", ExcelReportExporter)
        factory.register("pdf", PdfReportExporter)
        factory.register("csv", CsvReportExporter)
        # Act & Assert
        self.assertIsInstance(factory.create("xlsx"), ExcelReportExporter)
        self.assertIsInstance(factory.create("pdf"), PdfReportExporter)
        self.assertIsInstance(factory.create("csv"), CsvReportExporter)
        with self.assertRaises(ValidationException):
            factory.create("docx")

    def test_13_lsp_polymorphic_commercial_submissions_withdraw(self) -> None:
        # Arrange: Cross-Module LSP — TV1 base CommercialSubmission holds TV1 subclasses AND TV2 PaymentClaim
        submissions: list[CommercialSubmission] = [
            LeaseRequest("DK1", "A103", "Brand", "Ẩm thực", "An", "an@example.test", "0901234567", "2026-12-01"),
            RenewalRequest("YHD1", "HD1", "K1", "Gia hạn", "2026-12-31", "Xin gia hạn thêm 1 năm"),
            PaymentClaim("XN1", "K1", "INV001", 1_000_000, "FT2026113001", "2026-11-30"),
        ]
        # Act: polymorphic call without isinstance/downcast
        for sub in submissions:
            self.assertTrue(sub.can_withdraw())
            sub.withdraw("Không còn nhu cầu")
        # Assert: all 3 TV1+TV2 submissions honour base contract
        self.assertEqual([s.status for s in submissions], ["Đã rút", "Đã rút", "Đã rút"])
        self.assertTrue(all(not s.can_withdraw() for s in submissions))

    def test_14_invoice_sync_payment_status_transitions(self) -> None:
        # Arrange
        inv = Invoice("INV1", "HD1", "A101", "K1", "2026-11", "2026-11-30", "2026-12-10", [InvoiceLine("Thuê", 1, 1_000_000)], tax=0.1)
        # Act & Assert: 1,100,000 total
        inv.sync_payment_status(500_000)
        self.assertEqual(inv.status, InvoiceStatus.PARTIAL_PAID)
        inv.sync_payment_status(1_100_000)
        self.assertEqual(inv.status, InvoiceStatus.PAID)

    def test_15_exception_polymorphic_http_status_and_factory_ocp(self) -> None:
        # Arrange: base BaduException subclasses carry polymorphic http_status (0 isinstance checks)
        samples: list[tuple[BaduException, int]] = [
            (ValidationException("Sai dữ liệu"), 400),
            (StateTransitionException("Sai trạng thái"), 400),
            (UnauthorizedRoleException("Cấm quyền"), 403),
            (NotFoundException("Không thấy"), 404),
            (ConflictException("Xung đột"), 409),
            (DataAccessException("Lỗi CSDL"), 500),
        ]

        class HtmlMockExporter(IReportExporter):
            content_type = "text/html"
            file_extension = "html"

            def export(self, title, headers, rows, metadata) -> bytes:
                return f"<h1>{title}</h1>".encode("utf-8")

        factory = ReportExporterFactory()
        factory.register("html", HtmlMockExporter)
        # Act
        statuses = [exc.http_status for exc, _ in samples]
        exported = factory.create("html").export("BC5", [], [], [])
        # Assert
        self.assertEqual(statuses, [expected for _, expected in samples])
        self.assertEqual(exported, b"<h1>BC5</h1>")

    def test_16_decorator_pattern_audits_report_export_without_modifying_exporter(self) -> None:
        # Arrange: GoF Structural Decorator wraps any IReportExporter and emits audit DomainEvent
        class StubExporter(IReportExporter):
            content_type = "text/plain"
            file_extension = "txt"

            def export(self, title, headers, rows, metadata) -> bytes:
                return f"{title}:{len(rows)}".encode("utf-8")

        bus = DomainEventBus()
        spy = SpyNotificationObserver()
        bus.attach(spy)
        decorated = AuditedReportExporterDecorator(StubExporter(), bus, actor="accountant")
        # Act
        payload = decorated.export("BC4 · Công nợ", ["A", "B"], [[1, 2], [3, 4]], [])
        # Assert
        self.assertEqual(payload, b"BC4 \xc2\xb7 C\xc3\xb4ng n\xe1\xbb\xa3:2")
        self.assertEqual(decorated.content_type, "text/plain")
        self.assertEqual(decorated.file_extension, "txt")
        self.assertEqual(len(spy.events), 1)
        self.assertEqual(spy.events[0].event_type, "REPORT_EXPORTED")
        self.assertIn("2 dòng", spy.events[0].message)

    def test_17_lease_request_unlink_lease_preserves_encapsulation(self) -> None:
        # Arrange
        req = LeaseRequest("DK10", "A103", "Brand", "Ẩm thực", "An", "an@example.test", "0901234567", "2026-12-01")
        req.decide("Đã duyệt", "Đạt điều kiện")
        req.link_lease("HD099")
        # Act & Assert: rejecting mismatched lease_id, then unlinking cleanly
        with self.assertRaises(StateTransitionException):
            req.unlink_lease("HD_OTHER")
        req.unlink_lease("HD099")
        self.assertIsNone(req.lease_id)
