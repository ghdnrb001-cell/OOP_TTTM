"""Regression tests for the billing improvements, real SQLite and pure domain."""
from __future__ import annotations

import json
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

from badu_mall.application.security import ActorContext
from badu_mall.domain.debt_aging import aging_bucket
from badu_mall.domain.entities_billing import (
    Invoice, InvoiceLine, MeterReading, ServiceRateConfig, Receipt, ReceiptAllocation, PaymentClaim,
)
from badu_mall.domain.enums import InvoiceStatus, LeaseStatus, MeterReadingKind
from badu_mall.domain.exceptions import ConflictException, ValidationException, StateTransitionException, UnauthorizedRoleException
from badu_mall.domain.interfaces import IServiceRateRepository, IPaymentMethodRepository, IInvoiceRepository, IReceiptRepository, IPaymentClaimRepository
from badu_mall.domain.patterns.pricing_strategy import UtilityRateStrategyRegistry
from badu_mall.presentation.composition_root import build_application
from badu_mall.presentation.state_serializer import serialize_bootstrap_state
from badu_mall.presentation.api_app import create_app


class TestBillingDomainImprovements(unittest.TestCase):
    def test_nonfinite_rates_and_whole_currency(self):
        for value in (float("nan"), float("inf"), float("-inf"), True):
            with self.subTest(value=value), self.assertRaises(ValidationException):
                ServiceRateConfig(2_000, 3_000, value, 20_000, 10_000, .1)
        with self.assertRaises(ValidationException):
            ServiceRateConfig(2000.5, 3000, 100, 20000, 10000, .1)

    def test_nonfinite_meter_and_correction_does_not_mutate(self):
        for value in (float("nan"), float("inf"), float("-inf")):
            with self.subTest(value=value), self.assertRaises(ValidationException):
                MeterReading("R", "L", "S", "PERIOD", "2026-11", "2026-11-30", 0, value, 0, 1)
        meter = MeterReading("R", "L", "S", "PERIOD", "2026-11", "2026-11-30", 0, 10, 0, 1)
        with self.assertRaises(ValidationException):
            meter.correct("2026-11-30", float("nan"), 2, 0, 0, "test", "2026-11-30")
        self.assertEqual(meter.e1, 10)
        self.assertEqual(meter.corrections, ())

    def test_nonfinite_invoice_line_and_bool_amount(self):
        for value in (float("nan"), float("inf"), float("-inf")):
            with self.subTest(value=value), self.assertRaises(ValidationException):
                InvoiceLine("Điện", value, 1000)
        with self.assertRaises(ValidationException):
            ReceiptAllocation("INV", True)

    def test_invalid_reason_does_not_change_entity_state(self):
        inv = Invoice("I", "L", "S", "T", "2026-11", "2026-11-30", "2026-12-10", [InvoiceLine("Rent", 1, 100)])
        receipt = Receipt("R", "T", "2026-11-30", "Tiền mặt", [ReceiptAllocation("I", 100)])
        claim = PaymentClaim("C", "T", "I", 100, "REF", "2026-11-30")
        for action in (lambda: inv.cancel(0, ""), lambda: receipt.reverse("", "2026-11-30"), lambda: claim.reject("")):
            with self.assertRaises(ValidationException):
                action()
        self.assertEqual(inv.status, InvoiceStatus.ISSUED)
        self.assertFalse(receipt.voided)
        self.assertEqual(claim.status, "Chờ duyệt")

    def test_strategy_tiered_flat_and_registry_extension(self):
        registry = UtilityRateStrategyRegistry()
        rates = ServiceRateConfig(2000, 3000, 100, 20000, 10000, .1)
        def cost(name):
            return sum(qty * price for _, qty, price in registry.resolve(name).build_utility_lines(150, 2, 10, rates))
        self.assertEqual(cost("tiered"), 490000)
        self.assertEqual(cost("flat"), 440000)
        registry.register("custom", lambda: registry.resolve("flat"))
        self.assertEqual(cost("custom"), cost("flat"))
        with self.assertRaises(ValidationException):
            registry.resolve("unknown")

    def test_aging_boundaries(self):
        as_of = date(2026, 11, 30)
        for days, expected in [(-1,0),(0,0),(1,1),(30,1),(31,2),(60,2),(61,3),(90,3),(91,4)]:
            with self.subTest(days=days):
                self.assertEqual(aging_bucket((as_of-timedelta(days=days)).isoformat(),as_of.isoformat()),expected)


class TestBillingSqliteImprovements(unittest.TestCase):
    def setUp(self):
        self.app = build_application(db_override=":memory:",seed=True,pbkdf2_iterations_override=1000)
        self.admin = ActorContext("admin", "admin")
        self.bill = ActorContext("bill", "accountant")
        self.lease = ActorContext("lease", "leasing")
        self.tenant = ActorContext("tenant", "K3", tenant_id="K3")

    def tearDown(self):
        self.app.db.close()

    def prepare_meter(self):
        draft = self.app.leasing_service.save_draft_lease(self.lease,None,"K3","2026-11-01","2026-11-30","standard",["A103"])
        self.app.leasing_service.change_lease_status(self.lease,draft.id,LeaseStatus.SIGNED.value)
        self.app.leasing_service.collect_deposit(self.bill,draft.id)
        self.app.leasing_service.handover(self.lease,draft.id,"OPEN","2026-11-01",{"A103":(200,10)})
        reading = self.app.billing_service.record_meter(self.admin,draft.id,"A103","2026-11","2026-11-30",250,12)
        return draft, reading

    def prepare_invoice(self):
        draft, _ = self.prepare_meter()
        return self.app.billing_service.issue_invoice(self.bill,draft.id,"A103","2026-11",0,"2026-12-10")

    def test_edit_and_delete_latest_reading_on_sqlite(self):
        _, r = self.prepare_meter()
        edited = self.app.billing_service.edit_meter(self.admin,r.id,"2026-11-30",251,13,"corrected")
        self.assertEqual(edited.e1,251)
        persisted = self.app.meter_repo.get_reading(r.id)
        self.assertEqual(persisted.w1,13)
        self.assertEqual(len(persisted.corrections),1)
        self.app.billing_service.delete_meter(self.admin,r.id,"removed erroneous reading")
        self.assertIsNone(self.app.meter_repo.get_reading(r.id))

    def test_issued_invoice_still_locks_meter(self):
        draft, r = self.prepare_meter()
        self.app.billing_service.issue_invoice(self.bill,draft.id,"A103","2026-11",0,"2026-12-10")
        with self.assertRaises(ConflictException):
            self.app.billing_service.edit_meter(self.admin,r.id,"2026-11-30",251,13,"test")
        with self.assertRaises(ConflictException):
            self.app.billing_service.delete_meter(self.admin,r.id,"test")

    def test_narrow_interfaces_still_supported_by_adapter(self):
        for contract in (IServiceRateRepository, IPaymentMethodRepository, IInvoiceRepository, IReceiptRepository, IPaymentClaimRepository):
            self.assertIsInstance(self.app.billing_repo, contract)

    def test_partial_claim_duplicate_confirm_and_reverse(self):
        inv = self.prepare_invoice()
        bill = self.app.billing_service
        claim = bill.submit_payment_claim(self.tenant,inv.id,100_000,"TEST-CLAIM-1","2026-11-30")
        with self.assertRaises(ConflictException):
            bill.submit_payment_claim(self.tenant,inv.id,100_000,"TEST-CLAIM-1","2026-11-30")
        with self.assertRaises(UnauthorizedRoleException):
            bill.process_payment_claim(self.tenant,claim.id,"Đã xác nhận","ok")
        approved = bill.process_payment_claim(self.bill,claim.id,"Đã xác nhận","ok")
        self.assertEqual(self.app.billing_repo.get_invoice(inv.id).status,InvoiceStatus.PARTIAL_PAID)
        self.assertEqual(bill.invoice_debt(inv),inv.total_amount()-100_000)
        with self.assertRaises(StateTransitionException):
            bill.process_payment_claim(self.bill,claim.id,"Đã xác nhận","duplicate")
        bill.reverse_receipt(self.bill,approved.receipt_id,"refund")
        self.assertEqual(self.app.billing_repo.get_claim(claim.id).status,"Đã hoàn tác")
        self.assertEqual(self.app.billing_repo.get_invoice(inv.id).status,InvoiceStatus.ISSUED)
        self.assertEqual(bill.invoice_debt(inv),inv.total_amount())

    def test_claim_confirmation_rolls_back_on_invoice_write_error(self):
        inv = self.prepare_invoice()
        bill = self.app.billing_service
        claim = bill.submit_payment_claim(self.tenant,inv.id,100_000,"TEST-CLAIM-2","2026-11-30")
        count = len(self.app.billing_repo.list_receipts())
        original = self.app.billing_repo.save_invoice
        def broken(_):
            raise RuntimeError("fault")
        self.app.billing_repo.save_invoice = broken
        try:
            with self.assertRaises(RuntimeError):
                bill.process_payment_claim(self.bill,claim.id,"Đã xác nhận","ok")
        finally:
            self.app.billing_repo.save_invoice = original
        self.assertEqual(len(self.app.billing_repo.list_receipts()),count)
        self.assertEqual(self.app.billing_repo.get_claim(claim.id).status,"Chờ duyệt")
        self.assertEqual(self.app.billing_repo.get_invoice(inv.id).status,InvoiceStatus.ISSUED)

    def test_aging_matches_total_debt_across_all_buckets(self):
        report = self.app.report_service
        bc4 = report.generate(self.bill,"BC4","2000-01-01","2026-11-30","2026-11-30")
        bc6 = report.generate(self.bill,"BC6",at_date="2026-11-30")
        self.assertEqual(sum(r[6] for r in bc4.rows),sum(r[6] for r in bc6.rows))
        self.assertTrue(bc6.rows)
        self.assertTrue(all(sum(r[1:6])==r[6] for r in bc6.rows))
        filtered = report.generate(self.bill,"BC6",at_date="2026-11-30",tenant_id="K1")
        bc4_filtered = report.generate(self.bill,"BC4","2000-01-01","2026-11-30","2026-11-30",tenant_id="K1")
        self.assertEqual(sum(r[6] for r in filtered.rows),sum(r[6] for r in bc4_filtered.rows))
        for fmt,signature in (("xlsx",b"PK"),("pdf",b"%PDF"),("csv",b"\xef\xbb\xbf")):
            result = report.export_report(self.bill,"BC6",fmt,at_date="2026-11-30")
            self.assertTrue(result.content.startswith(signature),fmt)

    def test_flat_config_injection_and_bootstrap(self):
        config = Path(__file__).resolve().parents[1]/"config"/"appsettings.json"
        raw = json.loads(config.read_text())
        raw["business"]["utility_rate_strategy"] = "flat"
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"config.json"
            p.write_text(json.dumps(raw))
            app=build_application(config_path=str(p),db_override=":memory:",seed=True,pbkdf2_iterations_override=1000)
            try:
                self.assertEqual(serialize_bootstrap_state(app)["rates"]["strategy"],"flat")
                d=app.leasing_service.save_draft_lease(self.lease,None,"K3","2026-11-01","2026-11-30","standard",["A103"])
                app.leasing_service.change_lease_status(self.lease,d.id,LeaseStatus.SIGNED.value)
                app.leasing_service.collect_deposit(self.bill,d.id)
                app.leasing_service.handover(self.lease,d.id,"OPEN","2026-11-01",{"A103":(200,10)})
                app.billing_service.record_meter(self.admin,d.id,"A103","2026-11","2026-11-30",350,12)
                invoice=app.billing_service.issue_invoice(self.bill,d.id,"A103","2026-11",0,"2026-12-10")
                self.assertIn("Điện cố định",[line.description for line in invoice.lines])
                self.assertEqual(invoice.total_amount(),6_974_000)
            finally:
                app.db.close()

    def test_bc6_denies_nonfinancial_roles(self):
        for role in ("lease", "tech", "tenant"):
            with self.subTest(role=role), self.assertRaises(UnauthorizedRoleException):
                self.app.report_service.generate(ActorContext(role), "BC6")

    def test_bc6_api_route(self):
        app=create_app(self.app)
        endpoint=lambda path: next(r.endpoint for r in app.routes if getattr(r,"path",None)==path)
        token=endpoint("/api/auth/staff-login")({"username":"admin","password":"demo123"})["token"]
        data=endpoint("/api/reports/{code}")("BC6",from_date="2026-09-01",to_date="2026-11-30",at_date="2026-11-30",floor=0,tenant_id="",x_auth_token=token)
        self.assertEqual(data["code"],"BC6")
        self.assertEqual(len(data["headers"]),7)


if __name__ == "__main__":
    unittest.main()
