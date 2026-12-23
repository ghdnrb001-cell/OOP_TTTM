"""[GoF Behavioral - Observer Pattern] Cross-module Event Bus (TV1 <-> TV2 Bridge).

Roles:
- Subject: INotificationSubject
- ConcreteSubject: DomainEventBus
- Observer: INotificationObserver
- ConcreteObserver: AuditLogObserver (production), SpyNotificationObserver (tests)
"""
from __future__ import annotations

from ..entities_operations import AuditLogEntry
from ..interfaces import DomainEvent, IClock, INotificationObserver, INotificationSubject, IOperationsRepository


class DomainEventBus(INotificationSubject):
    """Decoupled event publisher connecting TV1 (Leasing) and TV2 (Billing)."""

    def __init__(self) -> None:
        self._observers: list[INotificationObserver] = []

    def attach(self, observer: INotificationObserver) -> None:
        if observer not in self._observers:
            self._observers.append(observer)

    def detach(self, observer: INotificationObserver) -> None:
        if observer in self._observers:
            self._observers.remove(observer)

    def notify(self, event: DomainEvent) -> None:
        for observer in list(self._observers):
            observer.on_domain_event(event)


class AuditLogObserver(INotificationObserver):
    """Concrete Observer persisting audit trail entries on every domain action."""

    def __init__(self, ops_repo: IOperationsRepository, clock: IClock) -> None:
        self._ops_repo = ops_repo
        self._clock = clock

    def on_domain_event(self, event: DomainEvent) -> None:
        self._ops_repo.add_audit_log(
            AuditLogEntry(
                date_display=self._clock.now_display(),
                role=event.actor,
                msg=event.message,
            )
        )
