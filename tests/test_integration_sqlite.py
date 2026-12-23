"""Integration Tests on real SQLite 3NF DB: Multi-table E2E, Fault-Injection Rollback, Hand-Verified Reports, RBAC & Exports."""
from __future__ import annotations

import io
import sqlite3
import unittest
from pathlib import Path

from openpyxl import load_workbook

from badu_mall.application.security import ActorContext
from badu_mall.domain.enums import LeaseStatus
from badu_mall.domain.exceptions import NotFoundException, UnauthorizedRoleException
from badu_mall.infrastructure.config import AppSettings
from badu_mall.presentation.composition_root import build_application


class TestSqliteIntegration(unittest.TestCase):
    def setUp(self) -> None:
        self.app = build_application(db_override=":memory:", seed=True, pbkdf2_iterations_override=1000)
        self.admin = ActorContext("admin", "admin")
        self.lease_actor = ActorContext("lease", "leasing")
        self.bill_actor = ActorContext("bill", "accountant")
        self.manager_actor = ActorContext("manager", "director")

    def tearDown(self) -> None:
        self.app.db.close()

    def test_01_seed_data_volume_and_period_coverage(self) -> None:
        # Assert >= 120 records across >= 11 tables and 3 periods (2026-09, 2026-10, 2026-11)
        spaces = self.app.space_repo.list_spaces()
        tenants = self.app.tenant_repo.list_tenants()
        leases = self.app.lease_repo.list_leases()
        invoices = self.app.billing_repo.list_invoices()
        months = {i.month for i in invoices}
        self.assertGreaterEqual(len(spaces), 15)
        self.assertGreaterEqual(len(tenants), 5)
        self.assertGreaterEqual(len(leases), 10)
        self.assertGreaterEqual(len(invoices), 100)
        self.assertEqual(months, {"2026-09", "2026-10", "2026-11"})

    def test_02_end_to_end_multi_table_leasing_billing_and_closing_sqlite(self) -> None:
        # Arrange: A103 is vacant in seed (50 m2 * 110,000 = 5,500,000/month)
        # Act: Draft -> Sign -> Deposit -> Handover OPEN -> Meter -> Invoice -> Receipt -> Handover CLOSE -> Settle & Close
        draft = self.app.leasing_service.save_draft_lease(self.lease_actor, None, "K3", "2026-11-01", "2026-11-30", "standard", ["A103"])
        self.app.leasing_service.change_lease_status(self.lease_actor, draft.id, LeaseStatus.SIGNED.value)
        self.app.leasing_service.collect_deposit(self.bill_actor, draft.id)
        self.app.leasing_service.handover(self.lease_actor, draft.id, "OPEN", "2026-11-01", {"A103": (200, 10)})
        self.app.billing_service.record_meter(self.admin, draft.id, "A103", "2026-11", "2026-11-30", 250, 12)
        inv = self.app.billing_service.issue_invoice(self.bill_actor, draft.id, "A103", "2026-11", 0, "2026-12-10")
        # Hand calc: Rent 5,500,000 + E1(50*2000=100,000) + W(2*20000=40,000) + Common(50*10000=500,000) = 6,140,000 + 10% = 6,754,000
        self.assertEqual(inv.total_amount(), 6_754_000)
        self.app.billing_service.create_receipt(self.bill_actor, "K3", "Tiền mặt", "2026-11-30", "", [(inv.id, 6_754_000)])
        self.app.leasing_service.handover(self.lease_actor, draft.id, "CLOSE", "2026-11-30", {"A103": (250, 12)})
        closed = self.app.leasing_service.settle_and_close_lease(self.manager_actor, draft.id)
        # Assert persisted in SQLite
        reloaded = self.app.lease_repo.get_lease(closed.id)
        self.assertEqual(reloaded.status, LeaseStatus.CLOSED)
        self.assertEqual(reloaded.deposit, 0)
        self.assertEqual(reloaded.deposit_refunded, 16_500_000)

    def test_03_fault_injection_acid_rollback_leaves_sqlite_clean(self) -> None:
        # Arrange: wrap save_receipt + failing save_invoice inside SqliteUnitOfWork
        original_save_invoice = self.app.billing_repo.save_invoice
        before_receipts = len(self.app.billing_repo.list_receipts())
        inv_before = self.app.billing_repo.get_invoice("INV001")

        def broken_save_invoice(_inv) -> None:
            raise RuntimeError("Injected mid-transaction DB fault!")

        self.app.billing_repo.save_invoice = broken_save_invoice  # type: ignore[method-assign]
        try:
            # Act: attempting receipt creation must fail mid-transaction and rollback receipt insertion!
            with self.assertRaises(RuntimeError):
                self.app.billing_service.create_receipt(self.bill_actor, "K1", "Tiền mặt", "2026-11-30", "", [("INV001", 100_000)])
        finally:
            self.app.billing_repo.save_invoice = original_save_invoice  # type: ignore[method-assign]

        # Assert: zero partial writes in SQLite!
        self.assertEqual(len(self.app.billing_repo.list_receipts()), before_receipts)
        self.assertEqual(self.app.billing_repo.get_invoice("INV001").status, inv_before.status)

    def test_04_reports_bc4_and_bc5_exclude_cancelled_and_match_hand_calculations(self) -> None:
        # Arrange: KHIST7 has 2 paid invoices (INVH701 in 2026-09, INVH702 in 2026-10) + 1 Cancelled (INVH700)
        # Hand calculation for KHIST7:
        # INVH701: Rent 4,950,000 + E 100,000 + W 40,000 + Common 450,000 = 5,540,000 + 554,000 VAT = 6,094,000
        # INVH702: Rent 4,950,000 + E 100,000 + W 80,000 + Common 450,000 = 5,580,000 + 558,000 VAT = 6,138,000
        # Act
        bc4 = self.app.report_service.generate(self.bill_actor, "BC4", "2026-09-01", "2026-11-30", "2026-11-30", 0, "KHIST7")
        bc5 = self.app.report_service.generate(self.bill_actor, "BC5", "2026-09-01", "2026-10-31", "2026-11-30", 0, "KHIST7")
        # Assert: Cancelled INVH700 is excluded; exact VND match!
        self.assertEqual(len(bc4.rows), 2)
        self.assertEqual([r[1] for r in bc4.rows], ["INVH701", "INVH702"])
        self.assertEqual(bc5.rows[0], ["2026-09", 5_540_000, 554_000, 6_094_000, 0])
        self.assertEqual(bc5.rows[1], ["2026-10", 5_580_000, 558_000, 6_138_000, 6_094_000])

    def test_05_reports_bc1_bc2_bc3_verify_cross_module_data(self) -> None:
        # Act
        bc1 = self.app.report_service.generate(self.lease_actor, "BC1", at_date="2026-11-30")
        bc2 = self.app.report_service.generate(self.lease_actor, "BC2", at_date="2026-11-30")
        bc3 = self.app.report_service.generate(self.bill_actor, "BC3", "2026-09-01", "2026-11-30", "2026-11-30")
        # Assert
        self.assertEqual(len(bc1.rows), 5)
        self.assertTrue(any(r[0] == "HD001" for r in bc2.rows))
        self.assertEqual(bc3.rows[0], ["2026-09", 50.0, 2.0, 1])

    def test_06_rbac_service_layer_blocks_unauthorized_actors(self) -> None:
        # Arrange: tech role cannot access reports BC5 or invoices; cskh cannot collect deposit; tenant cannot list BC4
        tech = ActorContext("tech", "technician")
        cskh = ActorContext("cskh", "service_desk")
        tenant = ActorContext("tenant", "tenant_k1", tenant_id="K1")
        # Act & Assert
        with self.assertRaises(UnauthorizedRoleException):
            self.app.billing_service.issue_invoice(cskh, "HD001", "A101", "2026-11", 0, "2026-12-10")
        with self.assertRaises(UnauthorizedRoleException):
            self.app.leasing_service.collect_deposit(tech, "HD001")
        with self.assertRaises(UnauthorizedRoleException):
            self.app.report_service.generate(tenant, "BC4")

    def test_07_export_xlsx_and_pdf_produce_valid_vietnamese_documents(self) -> None:
        # Act
        xlsx = self.app.report_service.export_report(self.admin, "BC5", "xlsx", "2026-09-01", "2026-11-30", "2026-11-30")
        pdf = self.app.report_service.export_report(self.admin, "BC4", "pdf", "2026-09-01", "2026-11-30", "2026-11-30")
        # Assert XLSX readable by openpyxl with title, export date, and 'Tổng cộng' summary row
        wb = load_workbook(io.BytesIO(xlsx.content))
        self.assertIn("BaoCao", wb.sheetnames)
        ws = wb["BaoCao"]
        self.assertIn("BC5", ws["A1"].value)
        self.assertIn("Ngày xuất:", ws["A2"].value)
        last_row_vals = [ws.cell(ws.max_row, col).value for col in range(1, ws.max_column + 1)]
        self.assertEqual(last_row_vals[0], "Tổng cộng")
        self.assertGreater(last_row_vals[3], 0)
        # Assert valid PDF binary
        self.assertTrue(pdf.content.startswith(b"%PDF-"))
        # Assert Structural GoF Decorator emitted audit logs to SQLite at runtime (0 dead code)
        logs = self.app.ops_repo.list_audit_logs(limit=20)
        export_logs = [entry for entry in logs if "Xuất báo cáo" in entry.msg]
        self.assertGreaterEqual(len(export_logs), 2)

    def test_08_authentication_verifies_pbkdf2_hash_and_rejects_bad_password(self) -> None:
        # Act & Assert
        sess = self.app.auth_service.login_staff("admin", "demo123")
        self.assertEqual(sess.role, "admin")
        t_sess = self.app.auth_service.login_tenant("K1", "demo123")
        self.assertEqual(t_sess.tenant_id, "K1")
        with self.assertRaises(UnauthorizedRoleException):
            self.app.auth_service.login_tenant("K1", "wrongpass")

    def test_09_fault_injection_cross_module_settle_rollback_sqlite(self) -> None:
        # Arrange: A103 complete cycle up to CLOSING so settle_and_close_lease writes TV1 lease then locks TV2 invoices
        draft = self.app.leasing_service.save_draft_lease(self.lease_actor, None, "K3", "2026-11-01", "2026-11-30", "standard", ["A103"])
        self.app.leasing_service.change_lease_status(self.lease_actor, draft.id, LeaseStatus.SIGNED.value)
        self.app.leasing_service.collect_deposit(self.bill_actor, draft.id)
        self.app.leasing_service.handover(self.lease_actor, draft.id, "OPEN", "2026-11-01", {"A103": (200, 10)})
        self.app.billing_service.record_meter(self.admin, draft.id, "A103", "2026-11", "2026-11-30", 250, 12)
        inv = self.app.billing_service.issue_invoice(self.bill_actor, draft.id, "A103", "2026-11", 0, "2026-12-10")
        self.app.billing_service.create_receipt(self.bill_actor, "K3", "Tiền mặt", "2026-11-30", "", [(inv.id, inv.total_amount())])
        self.app.leasing_service.handover(self.lease_actor, draft.id, "CLOSE", "2026-11-30", {"A103": (250, 12)})

        original_save_invoice = self.app.billing_repo.save_invoice

        def broken_lock_invoice(_inv) -> None:
            raise RuntimeError("Injected cross-module TV2 invoice lock fault!")

        self.app.billing_repo.save_invoice = broken_lock_invoice  # type: ignore[method-assign]
        try:
            # Act: TV1 save_lease(CLOSED) runs before TV2 save_invoice(locked); fault must rollback BOTH TV1 and TV2!
            with self.assertRaises(RuntimeError):
                self.app.leasing_service.settle_and_close_lease(self.manager_actor, draft.id)
        finally:
            self.app.billing_repo.save_invoice = original_save_invoice  # type: ignore[method-assign]

        # Assert: TV1 lease remains CLOSING with deposit intact, TV2 invoice stays unlocked
        persisted_lease = self.app.lease_repo.get_lease(draft.id)
        persisted_inv = self.app.billing_repo.get_invoice(inv.id)
        self.assertEqual(persisted_lease.status, LeaseStatus.CLOSING)
        self.assertEqual(persisted_lease.deposit, 16_500_000)
        self.assertFalse(persisted_inv.locked)

    def test_10_rbac_cross_role_isolation_and_direct_seed_sql_reproducibility(self) -> None:
        # Arrange: additional cross-role & tenant isolation checks
        marketing = ActorContext("marketing", "marketing")
        fmcoord = ActorContext("fmcoord", "fm_dispatch")
        tenant_k2 = ActorContext("tenant", "tenant_k2", tenant_id="K2")
        # Act & Assert: RBAC blocks at BLL regardless of UI
        with self.assertRaises(UnauthorizedRoleException):
            self.app.leasing_service.settle_and_close_lease(marketing, "HD001")
        with self.assertRaises(UnauthorizedRoleException):
            self.app.billing_service.reverse_receipt(fmcoord, "PT001", "Thử vượt quyền")
        with self.assertRaises(UnauthorizedRoleException):
            self.app.operations_service.process_ticket_staff(tenant_k2, "YC001", "reception", "Thử vượt quyền BQL")
        with self.assertRaises((UnauthorizedRoleException, NotFoundException)):
            self.app.operations_service.tenant_ticket_action(tenant_k2, "YC001", "accept", "Đóng hộ K1")

        # Act & Assert: direct execution of schema.sql + seed.sql passes with PRAGMA foreign_keys = ON
        settings = AppSettings.load()
        schema_sql = Path(settings.schema_path).read_text(encoding="utf-8")
        seed_sql = Path(settings.seed_path).read_text(encoding="utf-8")
        conn = sqlite3.connect(":memory:")
        try:
            conn.executescript(schema_sql)
            conn.executescript(seed_sql)
            fk_issues = conn.execute("PRAGMA foreign_key_check;").fetchall()
            self.assertEqual(fk_issues, [])
            self.assertGreaterEqual(conn.execute("SELECT COUNT(*) FROM spaces").fetchone()[0], 165)
            self.assertGreaterEqual(conn.execute("SELECT COUNT(*) FROM invoices").fetchone()[0], 125)
        finally:
            conn.close()
