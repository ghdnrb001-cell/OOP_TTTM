"""In-Memory Fakes, Stubs, and Spies for 0-DB Headless Unit Testing (TV1 <-> TV2 Isolation)."""
from __future__ import annotations

from typing import Any

from badu_mall.domain.entities_billing import (
    Invoice,
    MeterReading,
    PaymentClaim,
    PaymentMethod,
    Receipt,
    ServiceRateConfig,
)
from badu_mall.domain.entities_leasing import Lease, LeaseRequest, MapUnit, RenewalRequest, Space, Tenant
from badu_mall.domain.entities_operations import (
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
from badu_mall.domain.interfaces import (
    DomainEvent,
    IBillingRepository,
    IClock,
    ILeaseRepository,
    IMeterRepository,
    INotificationObserver,
    IOperationsRepository,
    ISpaceRepository,
    ITenantRepository,
    IUnitOfWork,
    IUserRepository,
)


class FakeClock(IClock):
    def __init__(self, today: str = "2026-11-30") -> None:
        self._today = today

    def today_iso(self) -> str:
        return self._today

    def now_display(self) -> str:
        return "10:00:00 30/11/2026"

    def now_iso(self) -> str:
        return "2026-11-30T10:00:00+00:00"


class FakeUnitOfWork(IUnitOfWork):
    def __init__(self) -> None:
        self.committed = False
        self.rolled_back = False

    def __enter__(self) -> FakeUnitOfWork:
        self.committed = False
        self.rolled_back = False
        return self

    def __exit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
        if exc_type is not None or not self.committed:
            self.rollback()

    def commit(self) -> None:
        self.committed = True

    def rollback(self) -> None:
        self.rolled_back = True


class SpyNotificationObserver(INotificationObserver):
    def __init__(self) -> None:
        self.events: list[DomainEvent] = []

    def on_domain_event(self, event: DomainEvent) -> None:
        self.events.append(event)


class FakeSpaceRepository(ISpaceRepository):
    def __init__(self, spaces: list[Space] | None = None, units: list[MapUnit] | None = None) -> None:
        self._spaces = {s.id: s for s in (spaces or [])}
        self._units = {u.key: u for u in (units or [])}

    def list_spaces(self) -> list[Space]:
        return list(self._spaces.values())

    def get_space(self, space_id: str) -> Space | None:
        return self._spaces.get(space_id)

    def save_space(self, space: Space) -> None:
        self._spaces[space.id] = space

    def delete_space(self, space_id: str) -> None:
        self._spaces.pop(space_id, None)

    def list_map_units(self) -> list[MapUnit]:
        return list(self._units.values())

    def get_map_unit(self, unit_key: str) -> MapUnit | None:
        return self._units.get(unit_key)

    def save_map_unit(self, unit: MapUnit) -> None:
        self._units[unit.key] = unit


class FakeTenantRepository(ITenantRepository):
    def __init__(self, tenants: list[Tenant] | None = None) -> None:
        self._tenants = {t.id: t for t in (tenants or [])}

    def list_tenants(self) -> list[Tenant]:
        return list(self._tenants.values())

    def get_tenant(self, tenant_id: str) -> Tenant | None:
        return self._tenants.get(tenant_id)

    def find_by_tax_code(self, tax_code: str) -> Tenant | None:
        return next((t for t in self._tenants.values() if t.tax == tax_code), None)

    def save_tenant(self, tenant: Tenant) -> None:
        self._tenants[tenant.id] = tenant

    def delete_tenant(self, tenant_id: str) -> None:
        self._tenants.pop(tenant_id, None)


class FakeLeaseRepository(ILeaseRepository):
    def __init__(self, leases: list[Lease] | None = None) -> None:
        self._leases = {l.id: l for l in (leases or [])}
        self._requests: dict[str, LeaseRequest] = {}
        self._renewals: dict[str, RenewalRequest] = {}

    def list_leases(self) -> list[Lease]:
        return list(self._leases.values())

    def get_lease(self, lease_id: str) -> Lease | None:
        return self._leases.get(lease_id)

    def save_lease(self, lease: Lease) -> None:
        self._leases[lease.id] = lease

    def delete_lease(self, lease_id: str) -> None:
        self._leases.pop(lease_id, None)

    def list_requests(self) -> list[LeaseRequest]:
        return list(self._requests.values())

    def get_request(self, request_id: str) -> LeaseRequest | None:
        return self._requests.get(request_id)

    def save_request(self, req: LeaseRequest) -> None:
        self._requests[req.id] = req

    def list_renewals(self) -> list[RenewalRequest]:
        return list(self._renewals.values())

    def get_renewal(self, renewal_id: str) -> RenewalRequest | None:
        return self._renewals.get(renewal_id)

    def save_renewal(self, renewal: RenewalRequest) -> None:
        self._renewals[renewal.id] = renewal


class FakeMeterRepository(IMeterRepository):
    def __init__(self, readings: list[MeterReading] | None = None) -> None:
        self._readings = {r.id: r for r in (readings or [])}

    def list_readings(self) -> list[MeterReading]:
        return list(self._readings.values())

    def get_reading(self, reading_id: str) -> MeterReading | None:
        return self._readings.get(reading_id)

    def save_reading(self, reading: MeterReading) -> None:
        self._readings[reading.id] = reading

    def delete_reading(self, reading_id: str) -> None:
        self._readings.pop(reading_id, None)


class FakeBillingRepository(IBillingRepository):
    def __init__(self, invoices: list[Invoice] | None = None, receipts: list[Receipt] | None = None) -> None:
        self._rates = ServiceRateConfig(2000, 2500, 100, 20000, 10000, 0.1)
        self._methods = {"Chuyển khoản": PaymentMethod("Chuyển khoản", True), "Tiền mặt": PaymentMethod("Tiền mặt", True)}
        self._invoices = {i.id: i for i in (invoices or [])}
        self._receipts = {r.id: r for r in (receipts or [])}
        self._claims: dict[str, PaymentClaim] = {}

    def get_rates(self) -> ServiceRateConfig:
        return self._rates

    def save_rates(self, rates: ServiceRateConfig) -> None:
        self._rates = rates

    def list_methods(self) -> list[PaymentMethod]:
        return list(self._methods.values())

    def save_method(self, method: PaymentMethod) -> None:
        self._methods[method.name] = method

    def delete_method(self, name: str) -> None:
        self._methods.pop(name, None)

    def list_invoices(self) -> list[Invoice]:
        return list(self._invoices.values())

    def get_invoice(self, invoice_id: str) -> Invoice | None:
        return self._invoices.get(invoice_id)

    def save_invoice(self, invoice: Invoice) -> None:
        self._invoices[invoice.id] = invoice

    def list_receipts(self) -> list[Receipt]:
        return list(self._receipts.values())

    def get_receipt(self, receipt_id: str) -> Receipt | None:
        return self._receipts.get(receipt_id)

    def save_receipt(self, receipt: Receipt) -> None:
        self._receipts[receipt.id] = receipt

    def list_claims(self) -> list[PaymentClaim]:
        return list(self._claims.values())

    def get_claim(self, claim_id: str) -> PaymentClaim | None:
        return self._claims.get(claim_id)

    def save_claim(self, claim: PaymentClaim) -> None:
        self._claims[claim.id] = claim


class FakeUserRepository(IUserRepository):
    def __init__(self, users: list[UserAccount] | None = None) -> None:
        self._users = {u.id: u for u in (users or [])}

    def list_users(self) -> list[UserAccount]:
        return list(self._users.values())

    def get_by_username(self, username: str) -> UserAccount | None:
        return next((u for u in self._users.values() if u.username == username), None)

    def get_by_tenant(self, tenant_id: str) -> UserAccount | None:
        return next((u for u in self._users.values() if u.tenant_id == tenant_id and u.role.value == "tenant"), None)

    def save_user(self, user: UserAccount) -> None:
        self._users[user.id] = user


class FakeOperationsRepository(IOperationsRepository):
    def __init__(self) -> None:
        self._tickets: dict[str, MaintenanceTicket] = {}
        self._promos: dict[str, Promotion] = {}
        self._events: dict[str, MallEvent] = {}
        self._regs: dict[str, EventRegistration] = {}
        self._fb: dict[str, VisitorFeedback] = {}
        self._notices: dict[str, MallNotice] = {}
        self._inbox: list[InboxNotification] = []
        self.audits: list[AuditLogEntry] = []

    def list_tickets(self) -> list[MaintenanceTicket]:
        return list(self._tickets.values())

    def get_ticket(self, ticket_id: str) -> MaintenanceTicket | None:
        return self._tickets.get(ticket_id)

    def save_ticket(self, ticket: MaintenanceTicket) -> None:
        self._tickets[ticket.id] = ticket

    def list_promos(self) -> list[Promotion]:
        return list(self._promos.values())

    def get_promo(self, promo_id: str) -> Promotion | None:
        return self._promos.get(promo_id)

    def save_promo(self, promo: Promotion) -> None:
        self._promos[promo.id] = promo

    def list_events(self) -> list[MallEvent]:
        return list(self._events.values())

    def get_event(self, event_id: str) -> MallEvent | None:
        return self._events.get(event_id)

    def save_event(self, event: MallEvent) -> None:
        self._events[event.id] = event

    def delete_event(self, event_id: str) -> None:
        self._events.pop(event_id, None)

    def list_registrations(self) -> list[EventRegistration]:
        return list(self._regs.values())

    def save_registration(self, reg: EventRegistration) -> None:
        self._regs[reg.id] = reg

    def list_feedback(self) -> list[VisitorFeedback]:
        return list(self._fb.values())

    def get_feedback(self, feedback_id: str) -> VisitorFeedback | None:
        return self._fb.get(feedback_id)

    def save_feedback(self, fb: VisitorFeedback) -> None:
        self._fb[fb.id] = fb

    def list_notices(self) -> list[MallNotice]:
        return list(self._notices.values())

    def get_notice(self, notice_id: str) -> MallNotice | None:
        return self._notices.get(notice_id)

    def save_notice(self, notice: MallNotice) -> None:
        self._notices[notice.id] = notice

    def list_inbox(self, recipient: str | None = None) -> list[InboxNotification]:
        if recipient:
            return [n for n in self._inbox if n.recipient == recipient]
        return list(self._inbox)

    def upsert_inbox(self, note: InboxNotification) -> None:
        self._inbox.append(note)

    def mark_inbox_read(self, recipient: str, note_key: str | None = None) -> None:
        for n in self._inbox:
            if n.recipient == recipient and (note_key is None or n.key == note_key):
                n.read = True

    def list_audit_logs(self, limit: int = 100) -> list[AuditLogEntry]:
        return self.audits[:limit]

    def add_audit_log(self, entry: AuditLogEntry) -> None:
        self.audits.insert(0, entry)
