"""Domain & Infrastructure Abstractions (ISP & DIP) with zero SQL/HTTP imports."""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Sequence

if TYPE_CHECKING:
    from .entities_billing import (
        Invoice,
        MeterReading,
        PaymentClaim,
        PaymentMethod,
        Receipt,
        ServiceRateConfig,
    )
    from .entities_leasing import (
        Lease,
        LeaseRequest,
        MapUnit,
        RenewalRequest,
        Space,
        Tenant,
    )
    from .entities_operations import (
        AuditLogEntry,
        EventRegistration,
        InboxNotification,
        MaintenanceTicket,
        MallEvent,
        MallNotice,
        Promotion,
        UserAccount,
        VisitorFeedback,
    )


@dataclass(frozen=True)
class DomainEvent:
    """Event payload emitted by domain/application services to observers."""

    event_type: str
    actor: str
    message: str
    ref_id: str = ""
    recipient_hints: tuple[str, ...] = ()


class IClock(ABC):
    """Abstraction for current date/time so tests stay deterministic."""

    @abstractmethod
    def today_iso(self) -> str:
        """Return business reference date YYYY-MM-DD."""

    @abstractmethod
    def now_display(self) -> str:
        """Return human-readable timestamp for audit/history."""

    @abstractmethod
    def now_iso(self) -> str:
        """Return ISO-8601 UTC timestamp."""


class IUnitOfWork(ABC):
    """ACID Transaction boundary abstraction."""

    @abstractmethod
    def __enter__(self) -> IUnitOfWork:
        pass

    @abstractmethod
    def __exit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
        pass

    @abstractmethod
    def commit(self) -> None:
        pass

    @abstractmethod
    def rollback(self) -> None:
        pass


class IPricingStrategy(ABC):
    """[GoF Strategy] Rent calculation policy for a space in a lease."""

    @property
    @abstractmethod
    def code(self) -> str:
        pass

    @property
    @abstractmethod
    def label(self) -> str:
        pass

    @abstractmethod
    def validate_term(self, start_date: str, end_date: str) -> None:
        """Validate whether the lease term qualifies for this pricing policy."""

    @abstractmethod
    def compute_monthly_rent(self, space: Space) -> int:
        """Calculate monthly rent in VND for the given space."""


class IUtilityRateStrategy(ABC):
    """[GoF Strategy] Utility consumption pricing strategy."""

    @abstractmethod
    def build_utility_lines(
        self,
        kwh: float,
        water_m3: float,
        area_m2: float,
        rates: ServiceRateConfig,
    ) -> list[tuple[str, float, int]]:
        """Return list of (description, quantity, unit_price)."""


class INotificationObserver(ABC):
    """[GoF Observer] Subscriber reacting to domain events."""

    @abstractmethod
    def on_domain_event(self, event: DomainEvent) -> None:
        pass


class INotificationSubject(ABC):
    """[GoF Observer] Event publisher decoupled from concrete observers."""

    @abstractmethod
    def attach(self, observer: INotificationObserver) -> None:
        pass

    @abstractmethod
    def detach(self, observer: INotificationObserver) -> None:
        pass

    @abstractmethod
    def notify(self, event: DomainEvent) -> None:
        pass


class IReportExporter(ABC):
    """[GoF Factory Method product] Exports report table to bytes."""

    @property
    @abstractmethod
    def content_type(self) -> str:
        pass

    @property
    @abstractmethod
    def file_extension(self) -> str:
        pass

    @abstractmethod
    def export(
        self,
        title: str,
        headers: Sequence[str],
        rows: Sequence[Sequence[Any]],
        metadata: Sequence[tuple[str, str]],
    ) -> bytes:
        pass


class IPricingStrategyRegistry(ABC):
    """DIP abstraction for resolving & extending pricing policies (OCP)."""

    @abstractmethod
    def resolve(self, code: str, existing_lease: Lease | None = None) -> IPricingStrategy:
        pass


class IReportExporterFactory(ABC):
    """DIP abstraction for report exporter creation (Factory Method)."""

    @abstractmethod
    def create(self, format_name: str) -> IReportExporter:
        pass


class IPasswordHasher(ABC):
    """DIP abstraction for password hashing and verification."""

    @abstractmethod
    def hash_password(self, raw_password: str, salt: str | None = None) -> tuple[str, str]:
        pass

    @abstractmethod
    def verify(self, raw_password: str, expected_hash: str, salt: str) -> bool:
        pass


# --- Segregated Repositories (ISP) ---

class ISpaceRepository(ABC):
    @abstractmethod
    def list_spaces(self) -> list[Space]:
        pass

    @abstractmethod
    def get_space(self, space_id: str) -> Space | None:
        pass

    @abstractmethod
    def save_space(self, space: Space) -> None:
        pass

    @abstractmethod
    def delete_space(self, space_id: str) -> None:
        pass

    @abstractmethod
    def list_map_units(self) -> list[MapUnit]:
        pass

    @abstractmethod
    def get_map_unit(self, unit_key: str) -> MapUnit | None:
        pass

    @abstractmethod
    def save_map_unit(self, unit: MapUnit) -> None:
        pass


class ITenantRepository(ABC):
    @abstractmethod
    def list_tenants(self) -> list[Tenant]:
        pass

    @abstractmethod
    def get_tenant(self, tenant_id: str) -> Tenant | None:
        pass

    @abstractmethod
    def find_by_tax_code(self, tax_code: str) -> Tenant | None:
        pass

    @abstractmethod
    def save_tenant(self, tenant: Tenant) -> None:
        pass

    @abstractmethod
    def delete_tenant(self, tenant_id: str) -> None:
        pass


class ILeaseRepository(ABC):
    @abstractmethod
    def list_leases(self) -> list[Lease]:
        pass

    @abstractmethod
    def get_lease(self, lease_id: str) -> Lease | None:
        pass

    @abstractmethod
    def save_lease(self, lease: Lease) -> None:
        pass

    @abstractmethod
    def delete_lease(self, lease_id: str) -> None:
        pass

    @abstractmethod
    def list_requests(self) -> list[LeaseRequest]:
        pass

    @abstractmethod
    def get_request(self, request_id: str) -> LeaseRequest | None:
        pass

    @abstractmethod
    def save_request(self, req: LeaseRequest) -> None:
        pass

    @abstractmethod
    def list_renewals(self) -> list[RenewalRequest]:
        pass

    @abstractmethod
    def get_renewal(self, renewal_id: str) -> RenewalRequest | None:
        pass

    @abstractmethod
    def save_renewal(self, renewal: RenewalRequest) -> None:
        pass


class IMeterRepository(ABC):
    @abstractmethod
    def list_readings(self) -> list[MeterReading]:
        pass

    @abstractmethod
    def get_reading(self, reading_id: str) -> MeterReading | None:
        pass

    @abstractmethod
    def save_reading(self, reading: MeterReading) -> None:
        pass

    @abstractmethod
    def delete_reading(self, reading_id: str) -> None:
        pass


class IServiceRateRepository(ABC):
    @abstractmethod
    def get_rates(self) -> ServiceRateConfig:
        pass

    @abstractmethod
    def save_rates(self, rates: ServiceRateConfig) -> None:
        pass


class IPaymentMethodRepository(ABC):
    @abstractmethod
    def list_methods(self) -> list[PaymentMethod]:
        pass

    @abstractmethod
    def save_method(self, method: PaymentMethod) -> None:
        pass

    @abstractmethod
    def delete_method(self, name: str) -> None:
        pass


class IInvoiceRepository(ABC):
    @abstractmethod
    def list_invoices(self) -> list[Invoice]:
        pass

    @abstractmethod
    def get_invoice(self, invoice_id: str) -> Invoice | None:
        pass

    @abstractmethod
    def save_invoice(self, invoice: Invoice) -> None:
        pass


class IReceiptRepository(ABC):
    @abstractmethod
    def list_receipts(self) -> list[Receipt]:
        pass

    @abstractmethod
    def get_receipt(self, receipt_id: str) -> Receipt | None:
        pass

    @abstractmethod
    def save_receipt(self, receipt: Receipt) -> None:
        pass


class IPaymentClaimRepository(ABC):
    @abstractmethod
    def list_claims(self) -> list[PaymentClaim]:
        pass

    @abstractmethod
    def get_claim(self, claim_id: str) -> PaymentClaim | None:
        pass

    @abstractmethod
    def save_claim(self, claim: PaymentClaim) -> None:
        pass


class IInvoiceReceiptRepository(IInvoiceRepository, IReceiptRepository):
    """Contract for settlement and debt reporting."""


class ISettlementRepository(IInvoiceReceiptRepository, IPaymentClaimRepository):
    """Contract for cross-module settlement, excluding rate and method management."""


class IBillingRepository(IServiceRateRepository, IPaymentMethodRepository, ISettlementRepository):
    """Compatibility aggregate implemented by existing repository adapters."""


class IUserRepository(ABC):
    @abstractmethod
    def list_users(self) -> list[UserAccount]:
        pass

    @abstractmethod
    def get_by_username(self, username: str) -> UserAccount | None:
        pass

    @abstractmethod
    def get_by_tenant(self, tenant_id: str) -> UserAccount | None:
        pass

    @abstractmethod
    def save_user(self, user: UserAccount) -> None:
        pass


class IOperationsRepository(ABC):
    @abstractmethod
    def list_tickets(self) -> list[MaintenanceTicket]:
        pass

    @abstractmethod
    def get_ticket(self, ticket_id: str) -> MaintenanceTicket | None:
        pass

    @abstractmethod
    def save_ticket(self, ticket: MaintenanceTicket) -> None:
        pass

    @abstractmethod
    def list_promos(self) -> list[Promotion]:
        pass

    @abstractmethod
    def get_promo(self, promo_id: str) -> Promotion | None:
        pass

    @abstractmethod
    def save_promo(self, promo: Promotion) -> None:
        pass

    @abstractmethod
    def list_events(self) -> list[MallEvent]:
        pass

    @abstractmethod
    def get_event(self, event_id: str) -> MallEvent | None:
        pass

    @abstractmethod
    def save_event(self, event: MallEvent) -> None:
        pass

    @abstractmethod
    def delete_event(self, event_id: str) -> None:
        pass

    @abstractmethod
    def list_registrations(self) -> list[EventRegistration]:
        pass

    @abstractmethod
    def save_registration(self, reg: EventRegistration) -> None:
        pass

    @abstractmethod
    def list_feedback(self) -> list[VisitorFeedback]:
        pass

    @abstractmethod
    def get_feedback(self, feedback_id: str) -> VisitorFeedback | None:
        pass

    @abstractmethod
    def save_feedback(self, fb: VisitorFeedback) -> None:
        pass

    @abstractmethod
    def list_notices(self) -> list[MallNotice]:
        pass

    @abstractmethod
    def get_notice(self, notice_id: str) -> MallNotice | None:
        pass

    @abstractmethod
    def save_notice(self, notice: MallNotice) -> None:
        pass

    @abstractmethod
    def list_inbox(self, recipient: str | None = None) -> list[InboxNotification]:
        pass

    @abstractmethod
    def upsert_inbox(self, note: InboxNotification) -> None:
        pass

    @abstractmethod
    def mark_inbox_read(self, recipient: str, note_key: str | None = None) -> None:
        pass

    @abstractmethod
    def list_audit_logs(self, limit: int = 100) -> list[AuditLogEntry]:
        pass

    @abstractmethod
    def add_audit_log(self, entry: AuditLogEntry) -> None:
        pass
