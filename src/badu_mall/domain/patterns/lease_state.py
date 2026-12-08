"""[GoF Behavioral - State Pattern] Lease Lifecycle State Machine with Guards.

Roles:
- State: ILeaseState
- ConcreteState: DraftState, PendingApprovalState, ApprovedState, SignedState,
  ActiveState, ClosingState, ClosedState, CancelledState
- Context: Lease / LeaseLifecycleContext
"""
from __future__ import annotations

from abc import ABC, abstractmethod

from ..entities_leasing import Lease
from ..enums import LeaseStatus
from ..exceptions import StateTransitionException, UnauthorizedRoleException


class ILeaseState(ABC):
    @property
    @abstractmethod
    def status(self) -> LeaseStatus:
        pass

    @abstractmethod
    def submit_or_sign(self, lease: Lease, role: str, has_overlap: bool) -> LeaseStatus:
        pass

    @abstractmethod
    def approve(self, lease: Lease, role: str, has_overlap: bool) -> LeaseStatus:
        pass

    @abstractmethod
    def sign(self, lease: Lease, role: str, has_overlap: bool) -> LeaseStatus:
        pass


class _BaseLeaseState(ILeaseState):
    def submit_or_sign(self, lease: Lease, role: str, has_overlap: bool) -> LeaseStatus:
        raise StateTransitionException(f"Không thể gửi duyệt / ký từ trạng thái {self.status.value}.")

    def approve(self, lease: Lease, role: str, has_overlap: bool) -> LeaseStatus:
        raise StateTransitionException(f"Không thể phê duyệt từ trạng thái {self.status.value}.")

    def sign(self, lease: Lease, role: str, has_overlap: bool) -> LeaseStatus:
        raise StateTransitionException(f"Không thể ký hợp đồng từ trạng thái {self.status.value}.")


class DraftState(_BaseLeaseState):
    @property
    def status(self) -> LeaseStatus:
        return LeaseStatus.DRAFT

    def submit_or_sign(self, lease: Lease, role: str, has_overlap: bool) -> LeaseStatus:
        if role not in ("admin", "lease"):
            raise UnauthorizedRoleException("Chỉ kinh doanh hoặc admin được gửi duyệt / ký bản nháp.")
        if has_overlap:
            raise StateTransitionException("Gian không khả dụng hoặc trùng lịch thuê.")
        next_status = LeaseStatus.PENDING_APPROVAL if lease.needs_director_approval() else LeaseStatus.SIGNED
        lease.transition_to(next_status)
        return next_status

    def sign(self, lease: Lease, role: str, has_overlap: bool) -> LeaseStatus:
        if lease.needs_director_approval():
            raise StateTransitionException("Hợp đồng vượt ngưỡng 500 triệu phải gửi Giám đốc BQL duyệt.")
        return self.submit_or_sign(lease, role, has_overlap)


class PendingApprovalState(_BaseLeaseState):
    @property
    def status(self) -> LeaseStatus:
        return LeaseStatus.PENDING_APPROVAL

    def approve(self, lease: Lease, role: str, has_overlap: bool) -> LeaseStatus:
        if role not in ("admin", "manager"):
            raise UnauthorizedRoleException("Chỉ Giám đốc BQL hoặc admin được phê duyệt hợp đồng.")
        if has_overlap:
            raise StateTransitionException("Gian không khả dụng hoặc trùng lịch thuê.")
        lease.transition_to(LeaseStatus.APPROVED)
        return LeaseStatus.APPROVED


class ApprovedState(_BaseLeaseState):
    @property
    def status(self) -> LeaseStatus:
        return LeaseStatus.APPROVED

    def sign(self, lease: Lease, role: str, has_overlap: bool) -> LeaseStatus:
        if role not in ("admin", "lease"):
            raise UnauthorizedRoleException("Chỉ kinh doanh hoặc admin được ký hợp đồng.")
        if has_overlap:
            raise StateTransitionException("Gian không khả dụng hoặc trùng lịch thuê.")
        lease.transition_to(LeaseStatus.SIGNED)
        return LeaseStatus.SIGNED


class SignedState(_BaseLeaseState):
    @property
    def status(self) -> LeaseStatus:
        return LeaseStatus.SIGNED


class ActiveState(_BaseLeaseState):
    @property
    def status(self) -> LeaseStatus:
        return LeaseStatus.ACTIVE


class ClosingState(_BaseLeaseState):
    @property
    def status(self) -> LeaseStatus:
        return LeaseStatus.CLOSING


class ClosedState(_BaseLeaseState):
    @property
    def status(self) -> LeaseStatus:
        return LeaseStatus.CLOSED


class CancelledState(_BaseLeaseState):
    @property
    def status(self) -> LeaseStatus:
        return LeaseStatus.CANCELLED


class LeaseStateFactory:
    _STATES: dict[LeaseStatus, ILeaseState] = {
        LeaseStatus.DRAFT: DraftState(),
        LeaseStatus.PENDING_APPROVAL: PendingApprovalState(),
        LeaseStatus.APPROVED: ApprovedState(),
        LeaseStatus.SIGNED: SignedState(),
        LeaseStatus.ACTIVE: ActiveState(),
        LeaseStatus.CLOSING: ClosingState(),
        LeaseStatus.CLOSED: ClosedState(),
        LeaseStatus.CANCELLED: CancelledState(),
    }

    @classmethod
    def for_lease(cls, lease: Lease) -> ILeaseState:
        return cls._STATES[lease.status]
