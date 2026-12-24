"""[Module TV2 - BLL] Service Rates, Metering, Invoicing, Receipts & Payment Claims."""
from __future__ import annotations

from ..domain.entities_billing import (
    Invoice,
    MeterReading,
    PaymentClaim,
    PaymentMethod,
    Receipt,
    ServiceRateConfig,
)
from ..domain.interfaces import (
    IBillingRepository,
    IClock,
    ILeaseRepository,
    IMeterRepository,
    INotificationSubject,
    ITenantRepository,
    IUnitOfWork,
    IUtilityRateStrategy,
)
from .security import ActorContext
from .billing_components import DebtCalculator, ServiceRateService, MeterService, InvoiceService, ReceiptService, PaymentClaimService


class BillingService:
    """Stable facade over focused services; preserves existing public billing API."""

    def __init__(
        self,
        billing_repo: IBillingRepository,
        meter_repo: IMeterRepository,
        lease_repo: ILeaseRepository,
        tenant_repo: ITenantRepository,
        uow: IUnitOfWork,
        clock: IClock,
        event_bus: INotificationSubject,
        utility_strategy: IUtilityRateStrategy,
    ) -> None:
        self._debt = DebtCalculator(billing_repo)
        self._catalog = ServiceRateService(billing_repo, billing_repo, billing_repo, uow, event_bus)
        self._meters = MeterService(meter_repo, lease_repo, billing_repo, uow, clock, event_bus)
        self._invoice = InvoiceService(billing_repo, billing_repo, billing_repo, meter_repo, lease_repo, self._debt, utility_strategy, uow, event_bus)
        self._receipt = ReceiptService(billing_repo, billing_repo, billing_repo, billing_repo, tenant_repo, self._debt, uow, clock, event_bus)
        self._claim = PaymentClaimService(billing_repo, billing_repo, billing_repo, billing_repo, self._debt, uow, event_bus)

    def invoice_paid_map(self) -> dict[str, int]:
        return self._debt.invoice_paid_map()

    def invoice_debt(self, invoice: Invoice, paid_map: dict[str, int] | None = None) -> int:
        return self._debt.invoice_debt(invoice, paid_map)

    def update_rates(self, actor: ActorContext, e1: int, e2: int, threshold: float, water: int, common: int) -> ServiceRateConfig:
        return self._catalog.update_rates(actor, e1, e2, threshold, water, common)

    def add_payment_method(self, actor: ActorContext, name: str) -> PaymentMethod:
        return self._catalog.add_payment_method(actor, name)

    def toggle_payment_method(self, actor: ActorContext, name: str) -> PaymentMethod:
        return self._catalog.toggle_payment_method(actor, name)

    def delete_payment_method(self, actor: ActorContext, name: str, reason: str) -> None:
        return self._catalog.delete_payment_method(actor, name, reason)

    def record_meter(self, actor: ActorContext, lease_id: str, space_id: str, month: str, reading_date: str, e1: float, w1: float) -> MeterReading:
        return self._meters.record_meter(actor, lease_id, space_id, month, reading_date, e1, w1)

    def edit_meter(self, actor: ActorContext, reading_id: str, new_date: str, new_e1: float, new_w1: float, reason: str) -> MeterReading:
        return self._meters.edit_meter(actor, reading_id, new_date, new_e1, new_w1, reason)

    def delete_meter(self, actor: ActorContext, reading_id: str, reason: str) -> None:
        return self._meters.delete_meter(actor, reading_id, reason)

    def preview_invoice(self, lease_id: str, space_id: str, month: str, discount: int) -> Invoice:
        return self._invoice.preview_invoice(lease_id, space_id, month, discount)

    def issue_invoice(self, actor: ActorContext, lease_id: str, space_id: str, month: str, discount: int, due: str) -> Invoice:
        return self._invoice.issue_invoice(actor, lease_id, space_id, month, discount, due)

    def cancel_invoice(self, actor: ActorContext, invoice_id: str, reason: str) -> Invoice:
        return self._invoice.cancel_invoice(actor, invoice_id, reason)

    def create_receipt(
        self,
        actor: ActorContext,
        tenant_id: str,
        method_name: str,
        receipt_date: str,
        reference: str,
        allocations_input: list[tuple[str, int]],
    ) -> Receipt:
        return self._receipt.create_receipt(actor, tenant_id, method_name, receipt_date, reference, allocations_input)

    def reverse_receipt(self, actor: ActorContext, receipt_id: str, reason: str) -> Receipt:
        return self._receipt.reverse_receipt(actor, receipt_id, reason)

    def submit_payment_claim(self, actor: ActorContext, invoice_id: str, amount: int, ref: str, transfer_date: str) -> PaymentClaim:
        return self._claim.submit_payment_claim(actor, invoice_id, amount, ref, transfer_date)

    def withdraw_payment_claim(self, actor: ActorContext, claim_id: str, reason: str) -> PaymentClaim:
        return self._claim.withdraw_payment_claim(actor, claim_id, reason)

    def process_payment_claim(self, actor: ActorContext, claim_id: str, status: str, reply: str) -> PaymentClaim:
        return self._claim.process_payment_claim(actor, claim_id, status, reply)

