"""Focused billing use cases and reusable debt calculation."""
from __future__ import annotations

from ..domain.date_utils import next_month, next_prefixed_id, require_date, require_text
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
from ..domain.enums import InvoiceStatus, LeaseStatus, MeterReadingKind
from ..domain.exceptions import ConflictException, NotFoundException, StateTransitionException, ValidationException
from ..domain.interfaces import (
    DomainEvent,
    IServiceRateRepository,
    IPaymentMethodRepository,
    IInvoiceRepository,
    IReceiptRepository,
    IPaymentClaimRepository,
    IClock,
    ILeaseRepository,
    IMeterRepository,
    INotificationSubject,
    ITenantRepository,
    IUnitOfWork,
    IUtilityRateStrategy,
)
from .security import ActorContext, AuthGuard


class DebtCalculator:
    """DebtCalculator use cases."""

    def __init__(self, receipts: IReceiptRepository) -> None:
        self._receipts = receipts

    def invoice_paid_map(self) -> dict[str, int]:
        paid: dict[str, int] = {}
        for r in self._receipts.list_receipts():
            if not r.voided:
                for a in r.allocations:
                    paid[a.invoice_id] = paid.get(a.invoice_id, 0) + a.amount
        return paid


    def invoice_debt(self, invoice: Invoice, paid_map: dict[str, int] | None = None) -> int:
        if invoice.status == InvoiceStatus.CANCELLED:
            return 0
        pm = paid_map if paid_map is not None else self.invoice_paid_map()
        return max(0, invoice.total_amount() - pm.get(invoice.id, 0))


class ServiceRateService:
    """ServiceRateService use cases."""

    def __init__(self, rates: IServiceRateRepository, methods: IPaymentMethodRepository, receipts: IReceiptRepository, uow: IUnitOfWork, event_bus: INotificationSubject) -> None:
        self._rates = rates
        self._methods = methods
        self._receipts = receipts
        self._uow = uow
        self._bus = event_bus

    def update_rates(self, actor: ActorContext, e1: int, e2: int, threshold: float, water: int, common: int) -> ServiceRateConfig:
        AuthGuard.require_staff_module(actor, "services")
        with self._uow:
            current = self._rates.get_rates()
            updated = ServiceRateConfig(e1, e2, threshold, water, common, current.tax)
            self._rates.save_rates(updated)
            self._bus.notify(DomainEvent("RATES_UPDATED", actor.role, "Đã cập nhật giá demo"))
            self._uow.commit()
            return updated


    def add_payment_method(self, actor: ActorContext, name: str) -> PaymentMethod:
        AuthGuard.require_staff_module(actor, "methods")
        clean = require_text(name, "Tên phương thức", 100)
        with self._uow:
            if any(m.name.lower() == clean.lower() for m in self._methods.list_methods()):
                raise ConflictException("Tên phương thức đã tồn tại.")
            method = PaymentMethod(clean, active=True)
            self._methods.save_method(method)
            self._bus.notify(DomainEvent("METHOD_ADDED", actor.role, f"Đã thêm phương thức {clean}"))
            self._uow.commit()
            return method


    def toggle_payment_method(self, actor: ActorContext, name: str) -> PaymentMethod:
        AuthGuard.require_staff_module(actor, "methods")
        with self._uow:
            method = next((m for m in self._methods.list_methods() if m.name == name), None)
            if not method:
                raise NotFoundException("Không tìm thấy phương thức.")
            method.toggle()
            self._methods.save_method(method)
            self._bus.notify(DomainEvent("METHOD_TOGGLED", actor.role, f"Đã cập nhật phương thức {name}"))
            self._uow.commit()
            return method


    def delete_payment_method(self, actor: ActorContext, name: str, reason: str) -> None:
        AuthGuard.require_staff_module(actor, "methods")
        clean_reason = require_text(reason, "Lý do", 500)
        with self._uow:
            if any(r.method == name for r in self._receipts.list_receipts()):
                raise ConflictException("Phương thức đã có phiếu thu. Chỉ được ngừng sử dụng.")
            self._methods.delete_method(name)
            self._bus.notify(DomainEvent("METHOD_DELETED", actor.role, f"Xóa phương thức {name} · {clean_reason}"))
            self._uow.commit()


class MeterService:
    """MeterService use cases."""

    def __init__(self, meter_repo: IMeterRepository, lease_repo: ILeaseRepository, invoices: IInvoiceRepository, uow: IUnitOfWork, clock: IClock, event_bus: INotificationSubject) -> None:
        self._meter_repo = meter_repo
        self._lease_repo = lease_repo
        self._invoices = invoices
        self._uow = uow
        self._clock = clock
        self._bus = event_bus

    def _last_reading(self, lease_id: str, space_id: str) -> MeterReading | None:
        rank = {MeterReadingKind.OPEN: 0, MeterReadingKind.PERIOD: 1, MeterReadingKind.CLOSE: 2}
        rows = [m for m in self._meter_repo.list_readings() if m.lease == lease_id and m.space == space_id]
        if not rows:
            return None
        rows.sort(key=lambda r: (r.date, rank[r.kind]))
        return rows[-1]


    def record_meter(self, actor: ActorContext, lease_id: str, space_id: str, month: str, reading_date: str, e1: float, w1: float) -> MeterReading:
        AuthGuard.require_staff_module(actor, "meters")
        with self._uow:
            lease = self._lease_repo.get_lease(lease_id)
            if not lease or lease.status != LeaseStatus.ACTIVE or not any(it.space == space_id for it in lease.items):
                raise ConflictException("Hợp đồng không đang thuê hoặc gian không thuộc hợp đồng.")
            previous = self._last_reading(lease_id, space_id)
            if not previous or previous.kind == MeterReadingKind.CLOSE:
                raise ConflictException("Thiếu baseline hoặc gian đã chốt đóng.")
            expected_month = previous.month if previous.kind == MeterReadingKind.OPEN else next_month(previous.month)
            if month != expected_month:
                raise ValidationException("Kỳ phải liên tiếp sau kỳ đã chốt, bắt đầu từ kỳ bàn giao.")
            if any(
                r.lease == lease_id and r.space == space_id and r.month == month and r.kind in (MeterReadingKind.PERIOD, MeterReadingKind.CLOSE)
                for r in self._meter_repo.list_readings()
            ):
                raise ConflictException("Kỳ này đã được chốt chỉ số.")
            if reading_date < previous.date or reading_date < (lease.received or lease.start) or reading_date > lease.end:
                raise ValidationException("Ngày chốt phải sau chỉ số trước và trong kỳ thuê.")

            rid = next_prefixed_id("CS", [m.id for m in self._meter_repo.list_readings()])
            reading = MeterReading(
                reading_id=rid,
                lease_id=lease_id,
                space_id=space_id,
                kind=MeterReadingKind.PERIOD,
                month=month,
                reading_date=reading_date,
                e0=previous.e1,
                e1=e1,
                w0=previous.w1,
                w1=w1,
            )
            self._meter_repo.save_reading(reading)
            self._bus.notify(DomainEvent("METER_RECORDED", actor.role, f"Đã chốt chỉ số {space_id} kỳ {month}", rid))
            self._uow.commit()
            return reading


    def edit_meter(self, actor: ActorContext, reading_id: str, new_date: str, new_e1: float, new_w1: float, reason: str) -> MeterReading:
        AuthGuard.require_staff_module(actor, "meters")
        with self._uow:
            reading = self._meter_repo.get_reading(reading_id)
            if not reading or reading.kind != MeterReadingKind.PERIOD:
                raise StateTransitionException("Chỉ được sửa bản chốt PERIOD.")
            lease = self._lease_repo.get_lease(reading.lease)
            if not lease or lease.status != LeaseStatus.ACTIVE:
                raise StateTransitionException("Hợp đồng không còn đang thuê.")
            latest = self._last_reading(reading.lease, reading.space)
            if latest is None or latest.id != reading.id:
                raise ConflictException("Chỉ sửa bản chốt mới nhất.")
            if any(
                i.lease == reading.lease and i.space == reading.space and i.month == reading.month and i.status != InvoiceStatus.CANCELLED
                for i in self._invoices.list_invoices()
            ):
                raise ConflictException("Đã phát hành hóa đơn cho kỳ này.")
            others = [
                r for r in self._meter_repo.list_readings()
                if r.lease == reading.lease and r.space == reading.space and r.id != reading_id
            ]
            rank = {MeterReadingKind.OPEN: 0, MeterReadingKind.PERIOD: 1, MeterReadingKind.CLOSE: 2}
            others.sort(key=lambda r: (r.date, rank[r.kind]))
            if not others:
                raise ConflictException("Thiếu chỉ số trước.")
            prev = others[-1]
            if new_date < prev.date or new_date < (lease.received or lease.start) or new_date > lease.end:
                raise ValidationException("Ngày chốt phải sau chỉ số trước và trong kỳ thuê.")
            reading.correct(new_date, new_e1, new_w1, prev.e1, prev.w1, reason, self._clock.now_iso())
            self._meter_repo.save_reading(reading)
            self._bus.notify(DomainEvent("METER_EDITED", actor.role, f"Sửa chỉ số {reading_id} · {reason}", reading_id))
            self._uow.commit()
            return reading


    def delete_meter(self, actor: ActorContext, reading_id: str, reason: str) -> None:
        AuthGuard.require_staff_module(actor, "meters")
        clean_reason = require_text(reason, "Lý do xóa", 500)
        with self._uow:
            reading = self._meter_repo.get_reading(reading_id)
            if not reading or reading.kind != MeterReadingKind.PERIOD:
                raise StateTransitionException("Chỉ được xóa bản chốt PERIOD.")
            lease = self._lease_repo.get_lease(reading.lease)
            latest = self._last_reading(reading.lease, reading.space)
            if not lease or lease.status != LeaseStatus.ACTIVE or latest is None or latest.id != reading.id:
                raise ConflictException("Chỉ xóa bản chốt mới nhất khi đang thuê.")
            if any(
                i.lease == reading.lease and i.space == reading.space and i.month == reading.month and i.status != InvoiceStatus.CANCELLED
                for i in self._invoices.list_invoices()
            ):
                raise ConflictException("Đã có hóa đơn; không được xóa chỉ số.")
            self._meter_repo.delete_reading(reading_id)
            self._bus.notify(DomainEvent("METER_DELETED", actor.role, f"Xóa chỉ số {reading_id} · {clean_reason}", reading_id))
            self._uow.commit()


class InvoiceService:
    """InvoiceService use cases."""

    def __init__(self, invoices: IInvoiceRepository, claims: IPaymentClaimRepository, rates: IServiceRateRepository, meter_repo: IMeterRepository, lease_repo: ILeaseRepository, debt: DebtCalculator, utility_strategy: IUtilityRateStrategy, uow: IUnitOfWork, event_bus: INotificationSubject) -> None:
        self._invoices = invoices
        self._claims = claims
        self._rates = rates
        self._meter_repo = meter_repo
        self._lease_repo = lease_repo
        self._debt = debt
        self._utility_strategy = utility_strategy
        self._uow = uow
        self._bus = event_bus

    def preview_invoice(self, lease_id: str, space_id: str, month: str, discount: int) -> Invoice:
        lease = self._lease_repo.get_lease(lease_id)
        if not lease or lease.status not in (LeaseStatus.ACTIVE, LeaseStatus.CLOSING):
            raise StateTransitionException("Chỉ lập hóa đơn cho hợp đồng đang thuê hoặc chờ thanh lý.")
        item = next((it for it in lease.items if it.space == space_id), None)
        if not item:
            raise ValidationException("Gian không thuộc hợp đồng.")
        if any(
            i.lease == lease_id and i.space == space_id and i.month == month and i.status != InvoiceStatus.CANCELLED
            for i in self._invoices.list_invoices()
        ):
            raise ConflictException("Đã có hóa đơn hợp lệ cho gian/kỳ.")
        readings = [
            r for r in self._meter_repo.list_readings()
            if r.lease == lease_id and r.space == space_id and r.month == month and r.kind in (MeterReadingKind.PERIOD, MeterReadingKind.CLOSE)
        ]
        if not readings:
            raise ConflictException("Chưa có chỉ số chốt kỳ.")
        rent_amount, days, billed_from, billed_to = lease.prorated_rent_for_month(item, month)
        if days <= 0:
            raise ValidationException("Gian không giao kỳ thuê.")
        issued = max(r.date for r in readings)
        if issued < billed_to:
            raise ConflictException("Chỉ số phải chốt đến cuối kỳ tính phí hoặc ngày trả thực tế.")

        de = sum(r.electric_consumed() for r in readings)
        dw = sum(r.water_consumed() for r in readings)
        rates = self._rates.get_rates()
        lines = [InvoiceLine(f"Tiền thuê ({days} ngày)", 1, rent_amount)]
        for desc, qty, price in self._utility_strategy.build_utility_lines(de, dw, item.area, rates):
            lines.append(InvoiceLine(desc, qty, price))

        return Invoice(
            invoice_id="XEM-TRUOC",
            lease_id=lease_id,
            space_id=space_id,
            tenant_id=lease.tenant,
            month=month,
            issued=issued,
            due=issued,
            lines=lines,
            discount=discount,
            tax=rates.tax,
            status=InvoiceStatus.ISSUED,
            billed_from=billed_from,
            billed_to=billed_to,
        )


    def issue_invoice(self, actor: ActorContext, lease_id: str, space_id: str, month: str, discount: int, due: str) -> Invoice:
        AuthGuard.require_staff_module(actor, "invoices")
        with self._uow:
            preview = self.preview_invoice(lease_id, space_id, month, discount)
            require_date(due, "Hạn thanh toán")
            if due < preview.issued:
                raise ValidationException("Hạn thu phải từ ngày phát hành.")
            inv_id = next_prefixed_id("INV", [i.id for i in self._invoices.list_invoices()])
            invoice = Invoice(
                invoice_id=inv_id,
                lease_id=preview.lease,
                space_id=preview.space,
                tenant_id=preview.tenant,
                month=preview.month,
                issued=preview.issued,
                due=due,
                lines=list(preview.lines),
                discount=preview.discount,
                tax=preview.tax,
                status=InvoiceStatus.ISSUED,
                billed_from=preview.billed_from,
                billed_to=preview.billed_to,
            )
            self._invoices.save_invoice(invoice)
            self._bus.notify(DomainEvent("INVOICE_ISSUED", actor.role, f"Đã phát hành {inv_id}", inv_id))
            self._uow.commit()
            return invoice


    def cancel_invoice(self, actor: ActorContext, invoice_id: str, reason: str) -> Invoice:
        AuthGuard.require_staff_module(actor, "invoices")
        with self._uow:
            invoice = self._invoices.get_invoice(invoice_id)
            if not invoice:
                raise NotFoundException("Không tìm thấy hóa đơn.")
            paid = self._debt.invoice_paid_map().get(invoice_id, 0)
            invoice.cancel(paid, reason)
            self._invoices.save_invoice(invoice)
            for claim in self._claims.list_claims():
                if claim.invoice == invoice_id and claim.status == "Chờ duyệt":
                    claim.reject(f"Hóa đơn đã hủy: {reason}")
                    self._claims.save_claim(claim)
            self._bus.notify(DomainEvent("INVOICE_CANCELLED", actor.role, f"Hủy hóa đơn {invoice_id} · {reason}", invoice_id))
            self._uow.commit()
            return invoice


class ReceiptService:
    """ReceiptService use cases."""

    def __init__(self, receipts: IReceiptRepository, invoices: IInvoiceRepository, claims: IPaymentClaimRepository, methods: IPaymentMethodRepository, tenant_repo: ITenantRepository, debt: DebtCalculator, uow: IUnitOfWork, clock: IClock, event_bus: INotificationSubject) -> None:
        self._receipts = receipts
        self._invoices = invoices
        self._claims = claims
        self._methods = methods
        self._tenant_repo = tenant_repo
        self._debt = debt
        self._uow = uow
        self._clock = clock
        self._bus = event_bus

    def create_receipt(
        self,
        actor: ActorContext,
        tenant_id: str,
        method_name: str,
        receipt_date: str,
        reference: str,
        allocations_input: list[tuple[str, int]],
    ) -> Receipt:
        AuthGuard.require_staff_module(actor, "payments")
        with self._uow:
            tenant = self._tenant_repo.get_tenant(tenant_id)
            if not tenant or tenant.inactive:
                raise ValidationException("Khách thuê không còn hoạt động.")
            method = next((m for m in self._methods.list_methods() if m.name == method_name and m.active), None)
            if not method:
                raise ValidationException("Phương thức thu đã ngừng hoặc không tồn tại.")
            clean_ref = (reference or "").strip()
            if method_name == "Chuyển khoản" and not clean_ref:
                raise ValidationException("Nhập mã giao dịch chuyển khoản để tránh ghi nhận trùng.")
            if clean_ref:
                ref_l = clean_ref.lower()
                if any(not r.voided and r.reference.lower() == ref_l for r in self._receipts.list_receipts()):
                    raise ConflictException("Mã giao dịch đã được ghi nhận.")
                if any(c.ref.lower() == ref_l and c.status in ("Chờ duyệt", "Đã xác nhận") for c in self._claims.list_claims()):
                    raise ConflictException("Mã giao dịch đã có báo thanh toán. Hãy xử lý ở Xác nhận thanh toán.")

            paid_map = self._debt.invoice_paid_map()
            allocs: list[ReceiptAllocation] = []
            touched_invoices: list[tuple[Invoice, int]] = []
            for inv_id, amt in allocations_input:
                if amt == 0:
                    continue
                inv = self._invoices.get_invoice(inv_id)
                debt_amt = self._debt.invoice_debt(inv, paid_map) if inv else 0
                if not inv or inv.tenant != tenant_id or inv.status == InvoiceStatus.CANCELLED or inv.locked or amt <= 0 or amt > debt_amt:
                    raise ValidationException("Số tiền phân bổ không hợp lệ hoặc vượt công nợ.")
                if receipt_date < inv.issued:
                    raise ValidationException("Ngày thu không được trước ngày phát hành hóa đơn.")
                allocs.append(ReceiptAllocation(inv_id, amt))
                touched_invoices.append((inv, paid_map.get(inv_id, 0) + amt))

            rid = next_prefixed_id("PT", [r.id for r in self._receipts.list_receipts()])
            receipt = Receipt(rid, tenant_id, receipt_date, method_name, allocs, clean_ref)
            self._receipts.save_receipt(receipt)
            for inv, new_paid in touched_invoices:
                inv.sync_payment_status(new_paid)
                self._invoices.save_invoice(inv)
            self._bus.notify(DomainEvent("RECEIPT_CREATED", actor.role, f"Đã ghi nhận phiếu thu {receipt.total_amount():,} ₫", rid))
            self._uow.commit()
            return receipt


    def reverse_receipt(self, actor: ActorContext, receipt_id: str, reason: str) -> Receipt:
        AuthGuard.require_staff_module(actor, "payments")
        with self._uow:
            receipt = self._receipts.get_receipt(receipt_id)
            if not receipt:
                raise NotFoundException("Không tìm thấy phiếu thu.")
            for al in receipt.allocations:
                inv = self._invoices.get_invoice(al.invoice_id)
                if not inv or inv.locked or inv.status == InvoiceStatus.CANCELLED:
                    raise ConflictException("Có hóa đơn đã khóa / hủy; không thể hoàn tác.")
            receipt.reverse(reason, self._clock.now_iso())
            self._receipts.save_receipt(receipt)
            paid_map = self._debt.invoice_paid_map()
            for al in receipt.allocations:
                inv = self._invoices.get_invoice(al.invoice_id)
                if inv:
                    inv.sync_payment_status(paid_map.get(inv.id, 0))
                    self._invoices.save_invoice(inv)
            for claim in self._claims.list_claims():
                if claim.receipt_id == receipt_id:
                    claim.mark_reversed(reason)
                    self._claims.save_claim(claim)
            self._bus.notify(DomainEvent("RECEIPT_REVERSED", actor.role, f"Hoàn tác phiếu thu {receipt_id} · {reason}", receipt_id))
            self._uow.commit()
            return receipt


class PaymentClaimService:
    """PaymentClaimService use cases."""

    def __init__(self, receipts: IReceiptRepository, invoices: IInvoiceRepository, claims: IPaymentClaimRepository, methods: IPaymentMethodRepository, debt: DebtCalculator, uow: IUnitOfWork, event_bus: INotificationSubject) -> None:
        self._receipts = receipts
        self._invoices = invoices
        self._claims = claims
        self._methods = methods
        self._debt = debt
        self._uow = uow
        self._bus = event_bus

    def submit_payment_claim(self, actor: ActorContext, invoice_id: str, amount: int, ref: str, transfer_date: str) -> PaymentClaim:
        tid = AuthGuard.require_tenant(actor)
        with self._uow:
            inv = self._invoices.get_invoice(invoice_id)
            paid_map = self._debt.invoice_paid_map()
            debt_amt = self._debt.invoice_debt(inv, paid_map) if inv else 0
            if not inv or inv.tenant != tid or inv.status == InvoiceStatus.CANCELLED or inv.locked or debt_amt <= 0:
                raise ConflictException("Hóa đơn không hợp lệ hoặc đã thu đủ.")
            if amount <= 0 or amount > debt_amt:
                raise ValidationException("Số tiền phải lớn hơn 0 và không vượt công nợ.")
            if transfer_date < inv.issued:
                raise ValidationException("Ngày chuyển không được trước ngày phát hành.")
            ref_l = (ref or "").strip().lower()
            if any(not r.voided and r.reference.lower() == ref_l for r in self._receipts.list_receipts()):
                raise ConflictException("Mã giao dịch đã có phiếu thu.")
            if any(c.ref.lower() == ref_l and c.status not in ("Từ chối", "Đã rút", "Đã hoàn tác") for c in self._claims.list_claims()):
                raise ConflictException("Mã tham chiếu đã tồn tại.")
            if any(c.invoice == invoice_id and c.status == "Chờ duyệt" for c in self._claims.list_claims()):
                raise ConflictException("Đã có thông báo đang chờ duyệt cho hóa đơn này.")

            cid = next_prefixed_id("XN", [c.id for c in self._claims.list_claims()])
            claim = PaymentClaim(cid, tid, invoice_id, amount, ref, transfer_date)
            self._claims.save_claim(claim)
            self._bus.notify(DomainEvent("CLAIM_SUBMITTED", "tenant", f"Đã gửi thông báo thanh toán {cid}", cid))
            self._uow.commit()
            return claim


    def withdraw_payment_claim(self, actor: ActorContext, claim_id: str, reason: str) -> PaymentClaim:
        tid = AuthGuard.require_tenant(actor)
        with self._uow:
            claim = self._claims.get_claim(claim_id)
            if not claim or claim.tenant != tid:
                raise NotFoundException("Không tìm thấy thông báo thanh toán.")
            claim.withdraw(reason)
            self._claims.save_claim(claim)
            self._bus.notify(DomainEvent("CLAIM_WITHDRAWN", "tenant", f"Đã rút {claim_id}", claim_id))
            self._uow.commit()
            return claim


    def process_payment_claim(self, actor: ActorContext, claim_id: str, status: str, reply: str) -> PaymentClaim:
        AuthGuard.require_staff_module(actor, "claims")
        with self._uow:
            claim = self._claims.get_claim(claim_id)
            if not claim:
                raise NotFoundException("Không tìm thấy thông báo thanh toán.")
            inv = self._invoices.get_invoice(claim.invoice)
            if not inv:
                raise NotFoundException("Không tìm thấy hóa đơn.")

            if claim.status != "Chờ duyệt":
                raise StateTransitionException("Thông báo đã được xử lý.")

            if status == "Đã xác nhận":
                method = next((m for m in self._methods.list_methods() if m.name == "Chuyển khoản" and m.active), None)
                if not method:
                    raise ConflictException("Phương thức Chuyển khoản đã ngừng sử dụng.")
                paid_map = self._debt.invoice_paid_map()
                debt_amt = self._debt.invoice_debt(inv, paid_map)
                if inv.tenant != claim.tenant or inv.locked or inv.status == InvoiceStatus.CANCELLED or claim.amount > debt_amt or claim.date < inv.issued:
                    raise ConflictException("Công nợ, ngày hoặc số tiền đã thay đổi; cần kiểm tra lại.")
                if any(not r.voided and (r.claim == claim.id or r.reference.lower() == claim.ref.lower()) for r in self._receipts.list_receipts()):
                    raise ConflictException("Giao dịch đã được ghi nhận.")
                rid = next_prefixed_id("PT", [r.id for r in self._receipts.list_receipts()])
                receipt = Receipt(
                    receipt_id=rid,
                    tenant_id=claim.tenant,
                    receipt_date=claim.date,
                    method="Chuyển khoản",
                    allocations=[ReceiptAllocation(inv.id, claim.amount)],
                    reference=claim.ref,
                    claim_id=claim.id,
                )
                claim.confirm(rid, reply)
                self._receipts.save_receipt(receipt)
                inv.sync_payment_status(paid_map.get(inv.id, 0) + claim.amount)
                self._invoices.save_invoice(inv)
            elif status == "Từ chối":
                claim.reject(reply)
            else:
                raise ValidationException("Kết quả đối chiếu không hợp lệ.")

            self._claims.save_claim(claim)
            self._bus.notify(DomainEvent("CLAIM_PROCESSED", actor.role, f"Đã xử lý {claim_id}", claim_id))
            self._uow.commit()
            return claim
