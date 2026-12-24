"""[Module TV2] Metering, Service Rates, Invoices, Receipts & Claims Entities."""
from __future__ import annotations

import math

from .date_utils import is_valid_month, require_date, require_text
from .entities_leasing import CommercialSubmission
from .enums import InvoiceStatus, MeterReadingKind
from .exceptions import ConflictException, StateTransitionException, ValidationException


def _finite_number(value: int | float, label: str) -> None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValidationException(f"{label} phải là số hữu hạn.")
    try:
        valid = math.isfinite(value)
    except OverflowError:
        valid = False
    if not valid:
        raise ValidationException(f"{label} phải là số hữu hạn.")


def _whole_money(value: int, label: str) -> None:
    _finite_number(value, label)
    if int(value) != value:
        raise ValidationException(f"{label} phải là số nguyên đồng.")


class ServiceRateConfig:
    """Active service rate snapshot for utilities and common area fee."""

    def __init__(
        self,
        e1: int,
        e2: int,
        threshold: float,
        water: int,
        common: int,
        tax: float,
    ) -> None:
        for value in (e1, e2, water, common):
            _whole_money(value, "Đơn giá")
        _finite_number(threshold, "Ngưỡng điện")
        _finite_number(tax, "VAT")
        if any(x < 0 for x in (e1, e2, threshold, water, common)) or not (0 <= tax <= 1):
            raise ValidationException("Bảng giá dịch vụ hoặc thuế VAT không hợp lệ.")
        self._e1 = int(e1)
        self._e2 = int(e2)
        self._threshold = float(threshold)
        self._water = int(water)
        self._common = int(common)
        self._tax = float(tax)

    @property
    def e1(self) -> int:
        return self._e1

    @property
    def e2(self) -> int:
        return self._e2

    @property
    def threshold(self) -> float:
        return self._threshold

    @property
    def water(self) -> int:
        return self._water

    @property
    def common(self) -> int:
        return self._common

    @property
    def tax(self) -> float:
        return self._tax


class PaymentMethod:
    """Lookup entity for payment methods."""

    def __init__(self, name: str, active: bool = True) -> None:
        self._name = require_text(name, "Tên phương thức", 100)
        self._active = bool(active)

    @property
    def name(self) -> str:
        return self._name

    @property
    def active(self) -> bool:
        return self._active

    def toggle(self) -> None:
        self._active = not self._active


class MeterReading:
    """Utility meter reading (OPEN / PERIOD / CLOSE) ensuring monotonic counters."""

    def __init__(
        self,
        reading_id: str,
        lease_id: str,
        space_id: str,
        kind: MeterReadingKind | str,
        month: str,
        reading_date: str,
        e0: float,
        e1: float,
        w0: float,
        w1: float,
        corrections: list[dict] | None = None,
    ) -> None:
        if not is_valid_month(month):
            raise ValidationException("Kỳ chỉ số không hợp lệ.")
        require_date(reading_date, "Ngày chốt chỉ số")
        if reading_date[:7] != month:
            raise ValidationException("Ngày chốt chỉ số phải thuộc kỳ.")
        for value in (e0, e1, w0, w1):
            _finite_number(value, "Chỉ số")
        if e0 < 0 or w0 < 0 or e1 < e0 or w1 < w0:
            raise ValidationException("Chỉ số mới phải lớn hơn hoặc bằng chỉ số cũ và không âm.")
        self._id = reading_id
        self._lease = lease_id
        self._space = space_id
        self._kind = MeterReadingKind(kind)
        self._month = month
        self._date = reading_date
        self._e0 = float(e0)
        self._e1 = float(e1)
        self._w0 = float(w0)
        self._w1 = float(w1)
        self._corrections: list[dict] = list(corrections or [])

    @property
    def id(self) -> str:
        return self._id

    @property
    def lease(self) -> str:
        return self._lease

    @property
    def space(self) -> str:
        return self._space

    @property
    def kind(self) -> MeterReadingKind:
        return self._kind

    @property
    def month(self) -> str:
        return self._month

    @property
    def date(self) -> str:
        return self._date

    @property
    def e0(self) -> float:
        return self._e0

    @property
    def e1(self) -> float:
        return self._e1

    @property
    def w0(self) -> float:
        return self._w0

    @property
    def w1(self) -> float:
        return self._w1

    @property
    def corrections(self) -> tuple[dict, ...]:
        return tuple(self._corrections)

    def electric_consumed(self) -> float:
        return self._e1 - self._e0

    def water_consumed(self) -> float:
        return self._w1 - self._w0

    def correct(
        self,
        new_date: str,
        new_e1: float,
        new_w1: float,
        prev_e1: float,
        prev_w1: float,
        reason: str,
        timestamp: str,
    ) -> None:
        if self._kind != MeterReadingKind.PERIOD:
            raise StateTransitionException("Chỉ được sửa bản chốt PERIOD.")
        require_date(new_date, "Ngày chốt")
        if new_date[:7] != self._month:
            raise ValidationException("Ngày chốt phải thuộc đúng kỳ.")
        for value in (new_e1, new_w1, prev_e1, prev_w1):
            _finite_number(value, "Chỉ số")
        if prev_e1 < 0 or prev_w1 < 0 or new_e1 < prev_e1 or new_w1 < prev_w1:
            raise ValidationException("Chỉ số mới không được nhỏ hơn chỉ số kỳ trước.")
        clean_reason = require_text(reason, "Lý do sửa", 500)
        before = {"date": self._date, "e0": self._e0, "e1": self._e1, "w0": self._w0, "w1": self._w1}
        after = {"date": new_date, "e0": prev_e1, "e1": float(new_e1), "w0": prev_w1, "w1": float(new_w1)}
        self._date = new_date
        self._e0 = float(prev_e1)
        self._e1 = float(new_e1)
        self._w0 = float(prev_w1)
        self._w1 = float(new_w1)
        self._corrections.append({"at": timestamp, "reason": clean_reason, "before": before, "after": after})


class InvoiceLine:
    """Immutable invoice line item storing historical quantity and unit price snapshot."""

    def __init__(self, description: str, quantity: float, unit_price: int) -> None:
        _finite_number(quantity, "Số lượng")
        _whole_money(unit_price, "Đơn giá")
        _finite_number(quantity * unit_price, "Thành tiền")
        if quantity < 0 or unit_price < 0:
            raise ValidationException("Số lượng và đơn giá dòng hóa đơn không được âm.")
        self._description = require_text(description, "Khoản phí", 150)
        self._quantity = float(quantity)
        self._unit_price = int(unit_price)

    @property
    def description(self) -> str:
        return self._description

    @property
    def quantity(self) -> float:
        return self._quantity

    @property
    def unit_price(self) -> int:
        return self._unit_price

    def amount(self) -> int:
        return round(self._quantity * self._unit_price)


class Invoice:
    """Monthly billing invoice preserving historical pricing and financial invariants."""

    def __init__(
        self,
        invoice_id: str,
        lease_id: str,
        space_id: str,
        tenant_id: str,
        month: str,
        issued: str,
        due: str,
        lines: list[InvoiceLine],
        discount: int = 0,
        tax: float = 0.1,
        status: InvoiceStatus | str = InvoiceStatus.ISSUED,
        billed_from: str = "",
        billed_to: str = "",
        locked: bool = False,
        cancel_reason: str = "",
    ) -> None:
        if not is_valid_month(month):
            raise ValidationException("Kỳ hóa đơn không hợp lệ.")
        require_date(issued, "Ngày phát hành")
        require_date(due, "Hạn thanh toán")
        if due < issued:
            raise ValidationException("Hạn thanh toán không được trước ngày phát hành.")
        if not lines:
            raise ValidationException("Hóa đơn phải có ít nhất 1 dòng chi tiết.")
        _whole_money(discount, "Giảm giá")
        _finite_number(tax, "VAT")
        if discount < 0 or not (0 <= tax <= 1):
            raise ValidationException("Giảm giá hoặc VAT không hợp lệ.")
        self._id = invoice_id
        self._lease = lease_id
        self._space = space_id
        self._tenant = tenant_id
        self._month = month
        self._issued = issued
        self._due = due
        self._lines: list[InvoiceLine] = list(lines)
        self._discount = int(discount)
        self._tax = float(tax)
        self._status = InvoiceStatus(status)
        self._billed_from = billed_from
        self._billed_to = billed_to
        self._locked = bool(locked)
        self._cancel_reason = cancel_reason or ""
        if self.subtotal() < 0:
            raise ValidationException("Giảm giá vượt quá giá trị hóa đơn.")

    @property
    def id(self) -> str:
        return self._id

    @property
    def lease(self) -> str:
        return self._lease

    @property
    def space(self) -> str:
        return self._space

    @property
    def tenant(self) -> str:
        return self._tenant

    @property
    def month(self) -> str:
        return self._month

    @property
    def issued(self) -> str:
        return self._issued

    @property
    def due(self) -> str:
        return self._due

    @property
    def lines(self) -> tuple[InvoiceLine, ...]:
        return tuple(self._lines)

    @property
    def discount(self) -> int:
        return self._discount

    @property
    def tax(self) -> float:
        return self._tax

    @property
    def status(self) -> InvoiceStatus:
        return self._status

    @property
    def billed_from(self) -> str:
        return self._billed_from

    @property
    def billed_to(self) -> str:
        return self._billed_to

    @property
    def locked(self) -> bool:
        return self._locked

    @property
    def cancel_reason(self) -> str:
        return self._cancel_reason

    def subtotal(self) -> int:
        return sum(line.amount() for line in self._lines) - self._discount

    def vat_amount(self) -> int:
        return round(self.subtotal() * self._tax)

    def total_amount(self) -> int:
        return self.subtotal() + self.vat_amount()

    def lock(self) -> None:
        self._locked = True

    def sync_payment_status(self, total_paid: int) -> None:
        if self._status == InvoiceStatus.CANCELLED:
            return
        total = self.total_amount()
        if total_paid >= total:
            self._status = InvoiceStatus.PAID
        elif total_paid > 0:
            self._status = InvoiceStatus.PARTIAL_PAID
        else:
            self._status = InvoiceStatus.ISSUED

    def cancel(self, total_paid: int, reason: str) -> None:
        if self._status == InvoiceStatus.CANCELLED:
            raise StateTransitionException("Hóa đơn đã hủy.")
        if self._locked:
            raise StateTransitionException("Hóa đơn đã khóa sau quyết toán.")
        if total_paid > 0:
            raise ConflictException("Không thể hủy hóa đơn đã phát sinh thanh toán.")
        clean_reason = require_text(reason, "Lý do hủy hóa đơn", 500)
        self._status = InvoiceStatus.CANCELLED
        self._cancel_reason = clean_reason


class ReceiptAllocation:
    """[Association Class n-n] Receipt <-> Invoice allocation amount."""

    def __init__(self, invoice_id: str, amount: int) -> None:
        if isinstance(amount, bool) or not isinstance(amount, int) or amount <= 0:
            raise ValidationException("Số tiền phân bổ phải là số nguyên dương.")
        self._invoice_id = invoice_id
        self._amount = int(amount)

    @property
    def invoice_id(self) -> str:
        return self._invoice_id

    @property
    def amount(self) -> int:
        return self._amount


class Receipt:
    """Payment receipt supporting multi-invoice allocation and reversal trail."""

    def __init__(
        self,
        receipt_id: str,
        tenant_id: str,
        receipt_date: str,
        method: str,
        allocations: list[ReceiptAllocation],
        reference: str = "",
        claim_id: str = "",
        voided: bool = False,
        void_reason: str = "",
        void_at: str = "",
    ) -> None:
        require_date(receipt_date, "Ngày thu")
        if not allocations:
            raise ValidationException("Phiếu thu phải phân bổ cho ít nhất 1 hóa đơn.")
        inv_ids = [a.invoice_id for a in allocations]
        if len(set(inv_ids)) != len(inv_ids):
            raise ValidationException("Không được phân bổ trùng một hóa đơn trong cùng phiếu thu.")
        self._id = receipt_id
        self._tenant = tenant_id
        self._date = receipt_date
        self._method = require_text(method, "Phương thức thu", 100)
        self._allocations: list[ReceiptAllocation] = list(allocations)
        self._reference = (reference or "").strip()
        self._claim = claim_id or ""
        self._voided = bool(voided)
        self._void_reason = void_reason or ""
        self._void_at = void_at or ""

    @property
    def id(self) -> str:
        return self._id

    @property
    def tenant(self) -> str:
        return self._tenant

    @property
    def date(self) -> str:
        return self._date

    @property
    def method(self) -> str:
        return self._method

    @property
    def allocations(self) -> tuple[ReceiptAllocation, ...]:
        return tuple(self._allocations)

    @property
    def reference(self) -> str:
        return self._reference

    @property
    def claim(self) -> str:
        return self._claim

    @property
    def voided(self) -> bool:
        return self._voided

    @property
    def void_reason(self) -> str:
        return self._void_reason

    @property
    def void_at(self) -> str:
        return self._void_at

    def total_amount(self) -> int:
        return sum(a.amount for a in self._allocations)

    def reverse(self, reason: str, void_at_iso: str) -> None:
        if self._voided:
            raise StateTransitionException("Phiếu thu đã được hoàn tác trước đó.")
        clean_reason = require_text(reason, "Lý do hoàn tác", 500)
        self._voided = True
        self._void_reason = clean_reason
        self._void_at = void_at_iso


class PaymentClaim(CommercialSubmission):
    """[Cross-Module LSP: TV2 subclass of TV1 CommercialSubmission] Tenant transfer declaration."""

    def __init__(
        self,
        claim_id: str,
        tenant_id: str,
        invoice_id: str,
        amount: int,
        ref: str,
        transfer_date: str,
        status: str = "Chờ duyệt",
        reply: str = "",
        receipt_id: str | None = None,
    ) -> None:
        if isinstance(amount, bool) or not isinstance(amount, int) or amount <= 0:
            raise ValidationException("Số tiền chuyển khoản phải lớn hơn 0.")
        require_date(transfer_date, "Ngày chuyển khoản")
        if status not in ("Chờ duyệt", "Đã xác nhận", "Từ chối", "Đã rút", "Đã hoàn tác"):
            raise ValidationException("Trạng thái báo thanh toán không hợp lệ.")
        clean_ref = require_text(ref, "Mã tham chiếu", 100)
        super().__init__(claim_id, f"CK {invoice_id} · {clean_ref}", status, reply)
        self._tenant = tenant_id
        self._invoice = invoice_id
        self._amount = int(amount)
        self._ref = clean_ref
        self._date = transfer_date
        self._receipt_id = receipt_id or None

    @property
    def tenant(self) -> str:
        return self._tenant

    @property
    def invoice(self) -> str:
        return self._invoice

    @property
    def amount(self) -> int:
        return self._amount

    @property
    def ref(self) -> str:
        return self._ref

    @property
    def date(self) -> str:
        return self._date

    @property
    def receipt_id(self) -> str | None:
        return self._receipt_id

    def can_withdraw(self) -> bool:
        return self._status == "Chờ duyệt"

    def withdraw(self, reason: str) -> None:
        if not self.can_withdraw():
            raise StateTransitionException("Chỉ rút được thông báo chưa đối chiếu.")
        clean_reason = require_text(reason, "Lý do rút", 500)
        self._status = "Đã rút"
        self._reply = clean_reason

    def confirm(self, receipt_id: str, reply: str) -> None:
        if self._status != "Chờ duyệt":
            raise StateTransitionException("Thông báo đã được xử lý.")
        self._status = "Đã xác nhận"
        self._receipt_id = receipt_id
        self._reply = (reply or "").strip() or "Đã xác nhận"

    def reject(self, reply: str) -> None:
        if self._status != "Chờ duyệt":
            raise StateTransitionException("Thông báo đã được xử lý.")
        clean_reason = require_text(reply, "Lý do từ chối", 500)
        self._status = "Từ chối"
        self._reply = clean_reason

    def mark_reversed(self, reason: str) -> None:
        self._status = "Đã hoàn tác"
        self._reply = reason
