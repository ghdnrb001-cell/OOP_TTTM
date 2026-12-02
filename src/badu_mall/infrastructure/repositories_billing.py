"""[Module TV2 - DAL] Parameterized SQLite Repositories for Meters, Invoices, Receipts & Claims."""
from __future__ import annotations

import json
import sqlite3

from ..domain.entities_billing import (
    Invoice,
    InvoiceLine,
    MeterReading,
    PaymentClaim,
    PaymentMethod,
    Receipt,
    ReceiptAllocation,
    ServiceRateConfig,
)
from ..domain.exceptions import DataAccessException
from ..domain.interfaces import IBillingRepository, IMeterRepository
from .db_connection import DatabaseManager


class SqliteMeterRepository(IMeterRepository):
    def __init__(self, db: DatabaseManager) -> None:
        self._db = db

    @staticmethod
    def _to_reading(row: sqlite3.Row) -> MeterReading:
        return MeterReading(
            reading_id=row["id"],
            lease_id=row["lease_id"],
            space_id=row["space_id"],
            kind=row["kind"],
            month=row["month"],
            reading_date=row["reading_date"],
            e0=row["e0"],
            e1=row["e1"],
            w0=row["w0"],
            w1=row["w1"],
            corrections=json.loads(row["corrections_json"] or "[]"),
        )

    def list_readings(self) -> list[MeterReading]:
        rows = self._db.get_connection().execute("SELECT * FROM meter_readings ORDER BY id").fetchall()
        return [self._to_reading(r) for r in rows]

    def get_reading(self, reading_id: str) -> MeterReading | None:
        row = self._db.get_connection().execute("SELECT * FROM meter_readings WHERE id = ?", (reading_id,)).fetchone()
        return self._to_reading(row) if row else None

    def save_reading(self, reading: MeterReading) -> None:
        try:
            self._db.get_connection().execute(
                """
                INSERT INTO meter_readings (id, lease_id, space_id, kind, month, reading_date, e0, e1, w0, w1, corrections_json)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    reading_date = excluded.reading_date,
                    e0 = excluded.e0,
                    e1 = excluded.e1,
                    w0 = excluded.w0,
                    w1 = excluded.w1,
                    corrections_json = excluded.corrections_json
                """,
                (
                    reading.id, reading.lease, reading.space, reading.kind.value, reading.month,
                    reading.date, reading.e0, reading.e1, reading.w0, reading.w1,
                    json.dumps(list(reading.corrections), ensure_ascii=False),
                ),
            )
        except sqlite3.Error as exc:
            raise DataAccessException(f"Lỗi lưu chỉ số {reading.id}: {exc}") from exc

    def delete_reading(self, reading_id: str) -> None:
        try:
            self._db.get_connection().execute("DELETE FROM meter_readings WHERE id = ?", (reading_id,))
        except sqlite3.Error as exc:
            raise DataAccessException(f"Lỗi xóa chỉ số {reading_id}: {exc}") from exc


class SqliteBillingRepository(IBillingRepository):
    def __init__(self, db: DatabaseManager) -> None:
        self._db = db

    def get_rates(self) -> ServiceRateConfig:
        r = self._db.get_connection().execute("SELECT * FROM service_rates WHERE id = 1").fetchone()
        if not r:
            return ServiceRateConfig(2000, 2500, 100, 20000, 10000, 0.1)
        return ServiceRateConfig(r["e1_rate"], r["e2_rate"], r["e_threshold"], r["water_rate"], r["common_rate"], r["tax_rate"])

    def save_rates(self, rates: ServiceRateConfig) -> None:
        try:
            self._db.get_connection().execute(
                """
                INSERT INTO service_rates (id, e1_rate, e2_rate, e_threshold, water_rate, common_rate, tax_rate)
                VALUES (1, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    e1_rate = excluded.e1_rate,
                    e2_rate = excluded.e2_rate,
                    e_threshold = excluded.e_threshold,
                    water_rate = excluded.water_rate,
                    common_rate = excluded.common_rate,
                    tax_rate = excluded.tax_rate
                """,
                (rates.e1, rates.e2, rates.threshold, rates.water, rates.common, rates.tax),
            )
        except sqlite3.Error as exc:
            raise DataAccessException(f"Lỗi lưu bảng giá: {exc}") from exc

    def list_methods(self) -> list[PaymentMethod]:
        rows = self._db.get_connection().execute("SELECT * FROM payment_methods ORDER BY name").fetchall()
        return [PaymentMethod(r["name"], bool(r["active"])) for r in rows]

    def save_method(self, method: PaymentMethod) -> None:
        try:
            self._db.get_connection().execute(
                """
                INSERT INTO payment_methods (name, active) VALUES (?, ?)
                ON CONFLICT(name) DO UPDATE SET active = excluded.active
                """,
                (method.name, int(method.active)),
            )
        except sqlite3.Error as exc:
            raise DataAccessException(f"Lỗi lưu phương thức {method.name}: {exc}") from exc

    def delete_method(self, name: str) -> None:
        try:
            self._db.get_connection().execute("DELETE FROM payment_methods WHERE name = ?", (name,))
        except sqlite3.Error as exc:
            raise DataAccessException(f"Lỗi xóa phương thức {name}: {exc}") from exc

    def _load_invoice_lines(self, invoice_id: str | None = None) -> dict[str, list[InvoiceLine]]:
        conn = self._db.get_connection()
        if invoice_id:
            rows = conn.execute("SELECT * FROM invoice_lines WHERE invoice_id = ? ORDER BY line_no", (invoice_id,)).fetchall()
        else:
            rows = conn.execute("SELECT * FROM invoice_lines ORDER BY invoice_id, line_no").fetchall()
        grouped: dict[str, list[InvoiceLine]] = {}
        for r in rows:
            grouped.setdefault(r["invoice_id"], []).append(InvoiceLine(r["description"], r["quantity"], r["unit_price"]))
        return grouped

    @staticmethod
    def _to_invoice(r: sqlite3.Row, lines: list[InvoiceLine]) -> Invoice:
        return Invoice(
            invoice_id=r["id"],
            lease_id=r["lease_id"],
            space_id=r["space_id"],
            tenant_id=r["tenant_id"],
            month=r["month"],
            issued=r["issued_date"],
            due=r["due_date"],
            lines=lines,
            discount=r["discount"],
            tax=r["tax_rate"],
            status=r["status"],
            billed_from=r["billed_from"],
            billed_to=r["billed_to"],
            locked=bool(r["locked"]),
            cancel_reason=r["cancel_reason"],
        )

    def list_invoices(self) -> list[Invoice]:
        rows = self._db.get_connection().execute("SELECT * FROM invoices ORDER BY id").fetchall()
        lines_map = self._load_invoice_lines()
        return [self._to_invoice(r, lines_map.get(r["id"], [])) for r in rows]

    def get_invoice(self, invoice_id: str) -> Invoice | None:
        r = self._db.get_connection().execute("SELECT * FROM invoices WHERE id = ?", (invoice_id,)).fetchone()
        if not r:
            return None
        lines_map = self._load_invoice_lines(invoice_id)
        return self._to_invoice(r, lines_map.get(invoice_id, []))

    def save_invoice(self, invoice: Invoice) -> None:
        conn = self._db.get_connection()
        try:
            conn.execute(
                """
                INSERT INTO invoices (
                    id, lease_id, space_id, tenant_id, month, issued_date, due_date,
                    billed_from, billed_to, discount, tax_rate, status, locked, cancel_reason
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    status = excluded.status,
                    locked = excluded.locked,
                    cancel_reason = excluded.cancel_reason
                """,
                (
                    invoice.id, invoice.lease, invoice.space, invoice.tenant, invoice.month,
                    invoice.issued, invoice.due, invoice.billed_from, invoice.billed_to,
                    invoice.discount, invoice.tax, invoice.status.value, int(invoice.locked), invoice.cancel_reason,
                ),
            )
            conn.execute("DELETE FROM invoice_lines WHERE invoice_id = ?", (invoice.id,))
            for idx, line in enumerate(invoice.lines, start=1):
                conn.execute(
                    "INSERT INTO invoice_lines (invoice_id, line_no, description, quantity, unit_price) VALUES (?, ?, ?, ?, ?)",
                    (invoice.id, idx, line.description, line.quantity, line.unit_price),
                )
        except sqlite3.Error as exc:
            raise DataAccessException(f"Lỗi lưu hóa đơn {invoice.id}: {exc}") from exc

    def _load_allocations(self, receipt_id: str | None = None) -> dict[str, list[ReceiptAllocation]]:
        conn = self._db.get_connection()
        if receipt_id:
            rows = conn.execute("SELECT * FROM receipt_allocations WHERE receipt_id = ? ORDER BY invoice_id", (receipt_id,)).fetchall()
        else:
            rows = conn.execute("SELECT * FROM receipt_allocations ORDER BY receipt_id, invoice_id").fetchall()
        grouped: dict[str, list[ReceiptAllocation]] = {}
        for r in rows:
            grouped.setdefault(r["receipt_id"], []).append(ReceiptAllocation(r["invoice_id"], r["amount"]))
        return grouped

    @staticmethod
    def _to_receipt(r: sqlite3.Row, allocs: list[ReceiptAllocation]) -> Receipt:
        return Receipt(
            receipt_id=r["id"],
            tenant_id=r["tenant_id"],
            receipt_date=r["receipt_date"],
            method=r["method_name"],
            allocations=allocs,
            reference=r["reference_code"],
            claim_id=r["claim_id"],
            voided=bool(r["voided"]),
            void_reason=r["void_reason"],
            void_at=r["void_at"],
        )

    def list_receipts(self) -> list[Receipt]:
        rows = self._db.get_connection().execute("SELECT * FROM receipts ORDER BY id").fetchall()
        alloc_map = self._load_allocations()
        return [self._to_receipt(r, alloc_map.get(r["id"], [])) for r in rows]

    def get_receipt(self, receipt_id: str) -> Receipt | None:
        r = self._db.get_connection().execute("SELECT * FROM receipts WHERE id = ?", (receipt_id,)).fetchone()
        if not r:
            return None
        alloc_map = self._load_allocations(receipt_id)
        return self._to_receipt(r, alloc_map.get(receipt_id, []))

    def save_receipt(self, receipt: Receipt) -> None:
        conn = self._db.get_connection()
        try:
            conn.execute(
                """
                INSERT INTO receipts (id, tenant_id, receipt_date, method_name, reference_code, claim_id, voided, void_reason, void_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    voided = excluded.voided,
                    void_reason = excluded.void_reason,
                    void_at = excluded.void_at
                """,
                (
                    receipt.id, receipt.tenant, receipt.date, receipt.method, receipt.reference,
                    receipt.claim, int(receipt.voided), receipt.void_reason, receipt.void_at,
                ),
            )
            conn.execute("DELETE FROM receipt_allocations WHERE receipt_id = ?", (receipt.id,))
            for al in receipt.allocations:
                conn.execute(
                    "INSERT INTO receipt_allocations (receipt_id, invoice_id, amount) VALUES (?, ?, ?)",
                    (receipt.id, al.invoice_id, al.amount),
                )
        except sqlite3.Error as exc:
            raise DataAccessException(f"Lỗi lưu phiếu thu {receipt.id}: {exc}") from exc

    def list_claims(self) -> list[PaymentClaim]:
        rows = self._db.get_connection().execute("SELECT * FROM payment_claims ORDER BY id").fetchall()
        return [
            PaymentClaim(r["id"], r["tenant_id"], r["invoice_id"], r["amount"], r["ref_code"], r["transfer_date"], r["status"], r["reply"], r["receipt_id"])
            for r in rows
        ]

    def get_claim(self, claim_id: str) -> PaymentClaim | None:
        r = self._db.get_connection().execute("SELECT * FROM payment_claims WHERE id = ?", (claim_id,)).fetchone()
        if not r:
            return None
        return PaymentClaim(r["id"], r["tenant_id"], r["invoice_id"], r["amount"], r["ref_code"], r["transfer_date"], r["status"], r["reply"], r["receipt_id"])

    def save_claim(self, claim: PaymentClaim) -> None:
        try:
            self._db.get_connection().execute(
                """
                INSERT INTO payment_claims (id, tenant_id, invoice_id, amount, ref_code, transfer_date, status, reply, receipt_id)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    status = excluded.status,
                    reply = excluded.reply,
                    receipt_id = excluded.receipt_id
                """,
                (claim.id, claim.tenant, claim.invoice, claim.amount, claim.ref, claim.date, claim.status, claim.reply, claim.receipt_id),
            )
        except sqlite3.Error as exc:
            raise DataAccessException(f"Lỗi lưu báo thanh toán {claim.id}: {exc}") from exc
