"""Service-Level Unit Tests (0 DB, Cross-Module TV1 <-> TV2 Isolation via Fakes/Mocks)."""
from __future__ import annotations

import unittest

from badu_mall.application.billing_service import BillingService
from badu_mall.application.leasing_service import LeasingService
from badu_mall.application.operations_service import OperationsService
from badu_mall.application.report_service import ReportService
from badu_mall.application.security import ActorContext, PasswordHasher
from badu_mall.domain.entities_billing import Invoice, InvoiceLine, MeterReading
from badu_mall.domain.entities_leasing import Lease, LeaseItem, Space, Tenant
from badu_mall.domain.enums import InvoiceStatus, LeaseStatus, MeterReadingKind, SpaceKind, TicketStatus
from badu_mall.domain.exceptions import ConflictException, UnauthorizedRoleException, ValidationException
from badu_mall.domain.interfaces import IReportExporter, IReportExporterFactory
from badu_mall.domain.patterns.notification_observer import DomainEventBus
from badu_mall.domain.patterns.pricing_strategy import PricingStrategyRegistry, TieredElectricRateStrategy
from tests.fakes import (
    FakeBillingRepository,
    FakeClock,
    FakeLeaseRepository,
    FakeMeterRepository,
    FakeOperationsRepository,
    FakeSpaceRepository,
    FakeTenantRepository,
    FakeUnitOfWork,
    FakeUserRepository,
    SpyNotificationObserver,
)


class TestServicesWithMocks(unittest.TestCase):
    def setUp(self) -> None:
        self.space_repo = FakeSpaceRepository([
            Space("A101", 1, "A", SpaceKind.RETAIL, 100, 100000),
            Space("A102", 1, "A", SpaceKind.RETAIL, 50, 100000),
            Space("A103", 1, "A", SpaceKind.RETAIL, 50, 110000),
        ])
        self.tenant_repo = FakeTenantRepository([
            Tenant("K1", "Mộc Coffee", "0100000001", "Ẩm thực", "moc@example.test"),
            Tenant("K2", "Lumi Fashion", "0100000002", "Thời trang", "lumi@example.test"),
        ])
        self.lease_repo = FakeLeaseRepository()
        self.meter_repo = FakeMeterRepository()
        self.billing_repo = FakeBillingRepository()
        self.user_repo = FakeUserRepository()
        self.ops_repo = FakeOperationsRepository()
        self.uow = FakeUnitOfWork()
        self.clock = FakeClock("2026-11-30")
        self.bus = DomainEventBus()
        self.spy = SpyNotificationObserver()
        self.bus.attach(self.spy)
        self.hasher = PasswordHasher(iterations=1000)

        self.leasing = LeasingService(
            self.space_repo, self.tenant_repo, self.lease_repo, self.meter_repo,
            self.billing_repo, self.user_repo, self.uow, self.clock, self.bus,
            PricingStrategyRegistry(), self.hasher,
        )
        self.billing = BillingService(
            self.billing_repo, self.meter_repo, self.lease_repo, self.tenant_repo,
            self.uow, self.clock, self.bus, TieredElectricRateStrategy(),
        )
        self.ops = OperationsService(
            self.ops_repo, self.lease_repo, self.space_repo, self.tenant_repo,
            self.uow, self.clock, self.bus,
        )

    def test_01_tv1_rejects_overlapping_signed_leases(self) -> None:
        # Arrange
        actor = ActorContext("lease", "leasing")
        l1 = self.leasing.save_draft_lease(actor, None, "K1", "2026-11-01", "2026-11-30", "standard", ["A103"])
        self.leasing.change_lease_status(actor, l1.id, LeaseStatus.SIGNED.value)
        # Act / Assert: second draft overlapping on A103 must fail
        with self.assertRaises(ConflictException):
            self.leasing.save_draft_lease(actor, None, "K2", "2026-11-15", "2026-12-15", "standard", ["A103"])

    def test_02_tv1_handover_open_blocked_until_full_deposit_collected(self) -> None:
        # Arrange
        lease_actor = ActorContext("lease", "leasing")
        bill_actor = ActorContext("bill", "accountant")
        l = self.leasing.save_draft_lease(lease_actor, None, "K1", "2026-11-01", "2026-11-30", "standard", ["A103"])
        self.leasing.change_lease_status(lease_actor, l.id, LeaseStatus.SIGNED.value)
        # Act & Assert: handover without deposit fails
        with self.assertRaises(ConflictException):
            self.leasing.handover(lease_actor, l.id, "OPEN", "2026-11-01", {"A103": (100, 10)})
        # Act: accountant collects deposit, then handover succeeds
        self.leasing.collect_deposit(bill_actor, l.id)
        updated = self.leasing.handover(lease_actor, l.id, "OPEN", "2026-11-01", {"A103": (100, 10)})
        self.assertEqual(updated.status, LeaseStatus.ACTIVE)

    def test_03_tv1_settle_close_blocked_by_mock_billing_when_debt_unpaid(self) -> None:
        # Arrange: TV1 uses FakeBillingRepository (stubbing TV2) containing an unpaid invoice
        lease = Lease("HD1", "K1", "2026-11-01", "2026-11-30", [LeaseItem("A101", 100, 10000000)], LeaseStatus.CLOSING, deposit=30000000, received="2026-11-01", returned="2026-11-30")
        self.lease_repo.save_lease(lease)
        self.meter_repo.save_reading(MeterReading("CS2", "HD1", "A101", MeterReadingKind.CLOSE, "2026-11", "2026-11-30", 1000, 1100, 50, 55))
        self.billing_repo.save_invoice(Invoice("INV1", "HD1", "A101", "K1", "2026-11", "2026-11-30", "2026-12-10", [InvoiceLine("Thuê", 1, 10000000)]))
        # Act & Assert
        with self.assertRaises(ConflictException):
            self.leasing.settle_and_close_lease(ActorContext("manager", "director"), "HD1")

    def test_04_tv2_issue_invoice_exact_hand_calculated_total(self) -> None:
        # Arrange: Lease stub from TV1 (100 m2, rent 10,000,000/month), 150 kWh, 5 m3
        lease = Lease("HD1", "K1", "2026-11-01", "2026-11-30", [LeaseItem("A101", 100, 10000000)], LeaseStatus.ACTIVE, received="2026-11-01")
        self.lease_repo.save_lease(lease)
        self.meter_repo.save_reading(MeterReading("CS1", "HD1", "A101", MeterReadingKind.OPEN, "2026-11", "2026-11-01", 1000, 1000, 50, 50))
        self.meter_repo.save_reading(MeterReading("CS2", "HD1", "A101", MeterReadingKind.PERIOD, "2026-11", "2026-11-30", 1000, 1150, 50, 55))
        # Hand calc: Rent 10,000,000 + E1(100*2000=200,000) + E2(50*2500=125,000) + W(5*20000=100,000) + Common(100*10000=1,000,000) = 11,425,000 + 10% VAT = 12,567,500
        # Act
        inv = self.billing.issue_invoice(ActorContext("bill", "accountant"), "HD1", "A101", "2026-11", 0, "2026-12-10")
        # Assert
        self.assertEqual(inv.subtotal(), 11_425_000)
        self.assertEqual(inv.total_amount(), 12_567_500)

    def test_05_tv2_blocks_duplicate_invoice_for_same_space_and_month(self) -> None:
        # Arrange
        lease = Lease("HD1", "K1", "2026-11-01", "2026-11-30", [LeaseItem("A101", 100, 10000000)], LeaseStatus.ACTIVE, received="2026-11-01")
        self.lease_repo.save_lease(lease)
        self.meter_repo.save_reading(MeterReading("CS2", "HD1", "A101", MeterReadingKind.PERIOD, "2026-11", "2026-11-30", 0, 50, 0, 2))
        bill = ActorContext("bill", "accountant")
        self.billing.issue_invoice(bill, "HD1", "A101", "2026-11", 0, "2026-12-10")
        # Act & Assert
        with self.assertRaises(ConflictException):
            self.billing.issue_invoice(bill, "HD1", "A101", "2026-11", 0, "2026-12-10")

    def test_06_tv2_receipt_rejects_overpayment_beyond_debt(self) -> None:
        # Arrange
        inv = Invoice("INV1", "HD1", "A101", "K1", "2026-11", "2026-11-30", "2026-12-10", [InvoiceLine("Thuê", 1, 1_000_000)], tax=0.1)
        self.billing_repo.save_invoice(inv)  # total 1,100,000
        # Act & Assert: paying 1,100,001 exceeds debt
        with self.assertRaises(ValidationException):
            self.billing.create_receipt(
                ActorContext("bill", "accountant"), "K1", "Tiền mặt", "2026-11-30", "", [("INV1", 1_100_001)]
            )

    def test_07_rbac_blocks_billing_role_from_approving_lease_directly(self) -> None:
        # Arrange
        lease = Lease("HD1", "K1", "2026-01-01", "2026-12-31", [LeaseItem("A101", 100, 50000000)], LeaseStatus.PENDING_APPROVAL)
        self.lease_repo.save_lease(lease)
        # Act & Assert
        with self.assertRaises(UnauthorizedRoleException):
            self.leasing.change_lease_status(ActorContext("bill", "accountant"), "HD1", LeaseStatus.APPROVED.value)

    def test_08_maintenance_7_stage_workflow_with_rework_loop(self) -> None:
        # Arrange
        self.lease_repo.save_lease(Lease("HD1", "K1", "2026-11-01", "2026-11-30", [LeaseItem("A101", 100, 10000000)], LeaseStatus.ACTIVE))
        t_actor = ActorContext("tenant", "tenant_k1", tenant_id="K1")
        # Act: Tenant creates -> CSKH receives -> Coordinator assigns -> Tech starts & finishes -> Supervisor rejects -> Tech finishes -> Supervisor approves -> Tenant accepts
        tk = self.ops.create_ticket(t_actor, "A101", "Điện", "Khẩn", "Mất điện quầy", "Cầu dao nhảy liên tục")
        self.ops.process_ticket_staff(ActorContext("cskh", "sd"), tk.id, "reception", "Đã tiếp nhận")
        self.ops.process_ticket_staff(ActorContext("fmcoord", "fm"), tk.id, "coordinator", "Giao KTV", "Trần An · Kỹ thuật viên")
        self.ops.process_ticket_staff(ActorContext("tech", "t1", technician_name="Trần An · Kỹ thuật viên"), tk.id, "tech", "Đang kiểm tra")
        self.ops.process_ticket_staff(ActorContext("tech", "t1", technician_name="Trần An · Kỹ thuật viên"), tk.id, "tech", "Đã thay CB")
        self.ops.reject_ticket_inspection(ActorContext("supervisor", "sup"), tk.id, "Cần đo tải lại")
        self.assertEqual(tk.status, TicketStatus.IN_PROGRESS)
        self.ops.process_ticket_staff(ActorContext("tech", "t1", technician_name="Trần An · Kỹ thuật viên"), tk.id, "tech", "Đã đo tải ổn định")
        self.ops.process_ticket_staff(ActorContext("supervisor", "sup"), tk.id, "supervisor", "Đạt chuẩn")
        self.ops.tenant_ticket_action(t_actor, tk.id, "accept", "Đã nhận bàn giao")
        # Assert
        self.assertEqual(tk.status, TicketStatus.COMPLETED)

    def test_09_password_hasher_never_stores_plaintext_and_verifies_salted_pbkdf2(self) -> None:
        # Arrange
        pw_hash, salt = self.hasher.hash_password("demo123")
        # Act / Assert
        self.assertNotEqual(pw_hash, "demo123")
        self.assertTrue(self.hasher.verify("demo123", pw_hash, salt))
        self.assertFalse(self.hasher.verify("wrong", pw_hash, salt))

    def test_10_tv2_reverse_receipt_restores_tv1_linked_invoice_via_mock_repos(self) -> None:
        # Arrange: TV2 isolated with FakeLeaseRepository & FakeBillingRepository (0 DB)
        self.lease_repo.save_lease(Lease("HD1", "K1", "2026-11-01", "2026-11-30", [LeaseItem("A101", 100, 10000000)], LeaseStatus.ACTIVE))
        inv = Invoice("INV1", "HD1", "A101", "K1", "2026-11", "2026-11-30", "2026-12-10", [InvoiceLine("Thuê", 1, 1_000_000)], tax=0.1)
        self.billing_repo.save_invoice(inv)
        bill = ActorContext("bill", "accountant")
        rcpt = self.billing.create_receipt(bill, "K1", "Tiền mặt", "2026-11-30", "", [("INV1", 1_100_000)])
        self.assertEqual(self.billing_repo.get_invoice("INV1").status, InvoiceStatus.PAID)
        # Act: reverse receipt safely without hard deletion
        voided = self.billing.reverse_receipt(bill, rcpt.id, "Nhập nhầm mã khách")
        # Assert
        self.assertTrue(voided.voided)
        self.assertEqual(self.billing_repo.get_invoice("INV1").status, InvoiceStatus.ISSUED)

    def test_11_tv2_report_service_accepts_mock_exporter_factory_dip(self) -> None:
        # Arrange: prove ReportService depends only on IReportExporterFactory & repository abstractions
        self.lease_repo.save_lease(Lease("HD1", "K1", "2026-11-01", "2026-11-30", [LeaseItem("A101", 100, 10000000)], LeaseStatus.ACTIVE, received="2026-11-01"))

        class StubExporter(IReportExporter):
            content_type = "text/plain"
            file_extension = "txt"

            def export(self, title, headers, rows, metadata) -> bytes:
                return f"{title}|{len(rows)}".encode("utf-8")

        class StubFactory(IReportExporterFactory):
            def create(self, format_name: str) -> IReportExporter:
                return StubExporter()

        svc = ReportService(self.space_repo, self.tenant_repo, self.lease_repo, self.meter_repo, self.billing_repo, self.clock, StubFactory())
        # Act
        out = svc.export_report(ActorContext("admin", "admin"), "BC1", "txt", at_date="2026-11-30")
        # Assert
        self.assertEqual(out.filename, "BC1_BaDu.txt")
        self.assertIn(b"BC1", out.content)
