"""[Module TV1 - BLL] Leasing, Spatial Map, Tenant, Request & Handover Service."""
from __future__ import annotations

from ..domain.date_utils import months_between, next_month, next_prefixed_id, require_date_range, require_text
from ..domain.entities_billing import MeterReading
from ..domain.entities_leasing import Lease, LeaseItem, LeaseRequest, RenewalRequest, Space, Tenant
from ..domain.entities_operations import UserAccount
from ..domain.enums import InvoiceStatus, LeaseStatus, MeterReadingKind, RequestStatus, UserRole
from ..domain.exceptions import ConflictException, NotFoundException, StateTransitionException, ValidationException
from ..domain.interfaces import (
    DomainEvent,
    ISettlementRepository,
    IClock,
    ILeaseRepository,
    IMeterRepository,
    INotificationSubject,
    IPasswordHasher,
    IPricingStrategyRegistry,
    ISpaceRepository,
    ITenantRepository,
    IUnitOfWork,
    IUserRepository,
)
from ..domain.patterns.lease_state import LeaseStateFactory
from .security import ActorContext, AuthGuard


class LeasingService:
    """Orchestrates spatial spaces, tenants, lease applications, contracts, and handover."""

    def __init__(
        self,
        space_repo: ISpaceRepository,
        tenant_repo: ITenantRepository,
        lease_repo: ILeaseRepository,
        meter_repo: IMeterRepository,
        billing_repo: ISettlementRepository,
        user_repo: IUserRepository,
        uow: IUnitOfWork,
        clock: IClock,
        event_bus: INotificationSubject,
        pricing_registry: IPricingStrategyRegistry,
        hasher: IPasswordHasher,
        default_tenant_password: str = "demo123",
    ) -> None:
        self._space_repo = space_repo
        self._tenant_repo = tenant_repo
        self._lease_repo = lease_repo
        self._meter_repo = meter_repo
        self._billing_repo = billing_repo
        self._user_repo = user_repo
        self._uow = uow
        self._clock = clock
        self._bus = event_bus
        self._pricing = pricing_registry
        self._hasher = hasher
        self._default_tenant_password = default_tenant_password

    @staticmethod
    def _next_id(prefix: str, existing_ids: list[str]) -> str:
        return next_prefixed_id(prefix, existing_ids)

    def space_availability(self, space: Space) -> tuple[str, str]:
        if space.off:
            return "Không khả dụng", "off"
        as_of = self._clock.today_iso()
        for l in self._lease_repo.list_leases():
            if l.status in (LeaseStatus.ACTIVE, LeaseStatus.CLOSING, LeaseStatus.SIGNED):
                if any(it.space == space.id for it in l.items) and l.start <= as_of and (
                    l.end >= as_of or l.status in (LeaseStatus.ACTIVE, LeaseStatus.CLOSING)
                ):
                    if l.status == LeaseStatus.ACTIVE:
                        return "Đang thuê", "busy"
                    if l.status == LeaseStatus.CLOSING:
                        return "Chờ thanh lý", "hold"
                    return "Đã giữ lịch", "hold"
        return "Trống", "free"

    def _has_space_lease_history(self, space_id: str) -> bool:
        return any(any(it.space == space_id for it in l.items) for l in self._lease_repo.list_leases())

    def _has_space_binding(self, space_id: str) -> bool:
        if any(
            l.status in (LeaseStatus.DRAFT, LeaseStatus.PENDING_APPROVAL, LeaseStatus.APPROVED, LeaseStatus.SIGNED, LeaseStatus.ACTIVE, LeaseStatus.CLOSING)
            and any(it.space == space_id for it in l.items)
            for l in self._lease_repo.list_leases()
        ):
            return True
        return any(
            r.space == space_id and r.status in (RequestStatus.PENDING.value, RequestStatus.APPROVED.value) and not r.lease_id
            for r in self._lease_repo.list_requests()
        )

    def _is_space_referenced(self, space_id: str) -> bool:
        return (
            self._has_space_lease_history(space_id)
            or any(r.space == space_id for r in self._lease_repo.list_requests())
            or any(m.space == space_id for m in self._meter_repo.list_readings())
            or any(i.space == space_id for i in self._billing_repo.list_invoices())
        )

    def save_map_space(
        self,
        actor: ActorContext,
        unit_key: str,
        code: str,
        kind: str,
        area: float,
        rate: int,
        off: bool,
        label: str = "",
    ) -> Space:
        AuthGuard.require_staff_module(actor, "map")
        with self._uow:
            unit = self._space_repo.get_map_unit(unit_key)
            if not unit:
                raise NotFoundException("Vị trí sơ đồ không tồn tại.")
            existing = self._space_repo.get_space(unit.space_id) if unit.space_id else None
            clean_code = existing.id if existing else (code or "").strip().upper()
            if not existing and self._space_repo.get_space(clean_code):
                raise ConflictException("Mã gian đã tồn tại.")
            if existing:
                has_hist = self._has_space_lease_history(existing.id)
                has_bind = self._has_space_binding(existing.id)
                existing.update_details(kind, area, rate, off, has_hist, has_bind)
                space = existing
            else:
                space = Space(clean_code, unit.floor, unit.zone, kind, area, rate, off, unit.key)
            unit.bind_space(space, label)
            self._space_repo.save_space(space)
            self._space_repo.save_map_unit(unit)
            self._bus.notify(DomainEvent("SPACE_SAVED", actor.role, f"Đã lưu gian {space.id} trực tiếp trên sơ đồ", space.id))
            self._uow.commit()
            return space

    def toggle_space_off(self, actor: ActorContext, space_id: str, reason: str) -> Space:
        AuthGuard.require_staff_module(actor, "map")
        clean_reason = require_text(reason, "Lý do", 500)
        with self._uow:
            space = self._space_repo.get_space(space_id)
            if not space:
                raise NotFoundException("Không tìm thấy gian hàng.")
            next_off = not space.off
            space.set_off(next_off, self._has_space_binding(space_id))
            self._space_repo.save_space(space)
            label = "Ngừng" if next_off else "Mở"
            self._bus.notify(DomainEvent("SPACE_TOGGLED", actor.role, f"{label} khai thác {space_id} · {clean_reason}", space_id))
            self._uow.commit()
            return space

    def delete_space(self, actor: ActorContext, space_id: str, reason: str) -> None:
        AuthGuard.require_staff_module(actor, "map")
        clean_reason = require_text(reason, "Lý do", 500)
        with self._uow:
            space = self._space_repo.get_space(space_id)
            if not space:
                raise NotFoundException("Không tìm thấy gian hàng.")
            if self._is_space_referenced(space_id):
                raise ConflictException("Không thể xóa: gian đã có hồ sơ liên quan.")
            unit = next((u for u in self._space_repo.list_map_units() if u.space_id == space_id), None)
            if unit:
                unit.release_to_reserve()
                self._space_repo.save_map_unit(unit)
            self._space_repo.delete_space(space_id)
            self._bus.notify(DomainEvent("SPACE_DELETED", actor.role, f"Xóa gian {space_id} · {clean_reason}", space_id))
            self._uow.commit()

    def save_tenant(self, actor: ActorContext, data: dict) -> Tenant:
        AuthGuard.require_staff_module(actor, "tenants")
        tid = (data.get("id") or "").strip()
        tax = (data.get("tax") or "").strip()
        with self._uow:
            dup = self._tenant_repo.find_by_tax_code(tax)
            if dup and dup.id != tid:
                raise ConflictException("Mã số thuế đã tồn tại.", field="tax")
            if tid:
                existing = self._tenant_repo.get_tenant(tid)
                if not existing:
                    raise NotFoundException("Hồ sơ khách thuê không tồn tại.")
                inactive = existing.inactive
            else:
                tid = self._next_id("K", [t.id for t in self._tenant_repo.list_tenants()])
                inactive = False
            tenant = Tenant(
                tenant_id=tid,
                name=data.get("name", ""),
                tax=tax,
                industry=data.get("industry", ""),
                email=data.get("email", ""),
                registered_name=data.get("registeredName", ""),
                address=data.get("address", ""),
                rep_name=data.get("repName", ""),
                rep_title=data.get("repTitle", ""),
                rep_phone=data.get("repPhone", ""),
                rep_email=data.get("repEmail", ""),
                contact_name=data.get("contactName", ""),
                contact_title=data.get("contactTitle", ""),
                phone=data.get("phone", ""),
                contact_address=data.get("contactAddress", ""),
                emergency_phone=data.get("emergencyPhone", ""),
                inactive=inactive,
            )
            self._tenant_repo.save_tenant(tenant)
            if not self._user_repo.get_by_tenant(tid):
                pw_hash, salt = self._hasher.hash_password(self._default_tenant_password)
                self._user_repo.save_user(
                    UserAccount(
                        user_id=f"U_{tid}",
                        username=f"tenant_{tid.lower()}",
                        password_hash=pw_hash,
                        salt=salt,
                        role=UserRole.TENANT,
                        display_name=tenant.name,
                        tenant_id=tid,
                        active=not tenant.inactive,
                    )
                )
            self._bus.notify(DomainEvent("TENANT_SAVED", actor.role, f"Đã lưu khách {tenant.name}", tenant.id))
            self._uow.commit()
            return tenant

    def update_tenant_profile(self, actor: ActorContext, data: dict) -> Tenant:
        tid = AuthGuard.require_tenant(actor)
        with self._uow:
            tenant = self._tenant_repo.get_tenant(tid)
            if not tenant or tenant.inactive:
                raise NotFoundException("Tài khoản khách thuê không khả dụng.")
            tenant.update_operational_contact(
                contact_name=data.get("contactName", ""),
                contact_title=data.get("contactTitle", ""),
                phone=data.get("phone", ""),
                email=data.get("email", ""),
                contact_address=data.get("contactAddress", ""),
                emergency_phone=data.get("emergencyPhone", ""),
            )
            self._tenant_repo.save_tenant(tenant)
            self._bus.notify(DomainEvent("TENANT_PROFILE_UPDATED", actor.role, f"Đã cập nhật thông tin liên hệ khách thuê {tid}", tid))
            self._uow.commit()
            return tenant

    def _tenant_has_open_obligations(self, tenant_id: str) -> bool:
        if any(l.tenant == tenant_id and l.status not in (LeaseStatus.CLOSED, LeaseStatus.CANCELLED) for l in self._lease_repo.list_leases()):
            return True
        if any(r.tenant == tenant_id and r.status == "Mới" for r in self._lease_repo.list_renewals()):
            return True
        receipts = [r for r in self._billing_repo.list_receipts() if not r.voided]
        paid_map: dict[str, int] = {}
        for rec in receipts:
            for al in rec.allocations:
                paid_map[al.invoice_id] = paid_map.get(al.invoice_id, 0) + al.amount
        for inv in self._billing_repo.list_invoices():
            if inv.tenant == tenant_id and inv.status != InvoiceStatus.CANCELLED:
                if inv.total_amount() - paid_map.get(inv.id, 0) > 0:
                    return True
        return any(c.tenant == tenant_id and c.status == "Chờ duyệt" for c in self._billing_repo.list_claims())

    def toggle_tenant_active(self, actor: ActorContext, tenant_id: str, reason: str) -> Tenant:
        AuthGuard.require_staff_module(actor, "tenants")
        clean_reason = require_text(reason, "Lý do", 500)
        with self._uow:
            tenant = self._tenant_repo.get_tenant(tenant_id)
            if not tenant:
                raise NotFoundException("Không tìm thấy khách thuê.")
            next_inactive = not tenant.inactive
            tenant.set_inactive(next_inactive, self._tenant_has_open_obligations(tenant_id))
            self._tenant_repo.save_tenant(tenant)
            self._bus.notify(DomainEvent("TENANT_TOGGLED", actor.role, f"Cập nhật trạng thái {tenant_id} · {clean_reason}", tenant_id))
            self._uow.commit()
            return tenant

    def delete_tenant(self, actor: ActorContext, tenant_id: str, reason: str) -> None:
        AuthGuard.require_staff_module(actor, "tenants")
        clean_reason = require_text(reason, "Lý do", 500)
        with self._uow:
            tenant = self._tenant_repo.get_tenant(tenant_id)
            if not tenant:
                raise NotFoundException("Không tìm thấy khách thuê.")
            referenced = (
                any(l.tenant == tenant_id for l in self._lease_repo.list_leases())
                or any(r.tenant == tenant_id for r in self._lease_repo.list_renewals())
                or any(i.tenant == tenant_id for i in self._billing_repo.list_invoices())
                or any(r.tenant == tenant_id for r in self._billing_repo.list_receipts())
                or any(c.tenant == tenant_id for c in self._billing_repo.list_claims())
            )
            if referenced:
                raise ConflictException("Hồ sơ đã có dữ liệu liên quan. Không được xóa.")
            self._tenant_repo.delete_tenant(tenant_id)
            self._bus.notify(DomainEvent("TENANT_DELETED", actor.role, f"Xóa khách {tenant_id} · {clean_reason}", tenant_id))
            self._uow.commit()

    def _has_lease_overlap(self, lease_id: str, start: str, end: str, space_ids: list[str]) -> bool:
        for sid in space_ids:
            sp = self._space_repo.get_space(sid)
            if not sp or sp.off:
                return True
        occupying = (LeaseStatus.SIGNED, LeaseStatus.ACTIVE, LeaseStatus.CLOSING)
        for other in self._lease_repo.list_leases():
            if other.id == lease_id or other.status not in occupying:
                continue
            if other.start <= end and start <= other.end:
                if any(it.space in space_ids for it in other.items):
                    return True
        return False

    def save_draft_lease(
        self,
        actor: ActorContext,
        lease_id: str | None,
        tenant_id: str,
        start: str,
        end: str,
        policy_code: str,
        space_ids: list[str],
    ) -> Lease:
        AuthGuard.require_staff_module(actor, "leases")
        AuthGuard.require_roles(actor, "admin", "lease")
        require_date_range(start, end)
        if not space_ids or len(set(space_ids)) != len(space_ids):
            raise ValidationException("Chọn ít nhất một gian và không chọn trùng gian.")

        with self._uow:
            tenant = self._tenant_repo.get_tenant(tenant_id)
            if not tenant or tenant.inactive:
                raise ValidationException("Chọn khách thuê đang hoạt động.")

            existing = self._lease_repo.get_lease(lease_id) if lease_id else None
            if lease_id and not existing:
                raise NotFoundException("Không tìm thấy hợp đồng.")
            if existing and existing.status != LeaseStatus.DRAFT:
                raise StateTransitionException("Chỉ sửa bản nháp.")

            strategy = self._pricing.resolve(policy_code, existing)
            strategy.validate_term(start, end)

            items: list[LeaseItem] = []
            for sid in space_ids:
                sp = self._space_repo.get_space(sid)
                if not sp or sp.off:
                    raise ValidationException(f"Gian {sid} không khả dụng.")
                rent_amount = strategy.compute_monthly_rent(sp)
                items.append(LeaseItem(sid, sp.area, rent_amount))

            target_id = existing.id if existing else self._next_id("HD", [l.id for l in self._lease_repo.list_leases()])
            if self._has_lease_overlap(target_id, start, end, space_ids):
                raise ConflictException("Gian không khả dụng hoặc trùng lịch thuê đã ký.")

            effective_policy = (existing.policy if existing and policy_code == "snapshot" else policy_code)
            if existing:
                existing.update_draft(tenant_id, start, end, items, effective_policy)
                lease = existing
                msg = f"Đã sửa bản nháp {lease.id}"
            else:
                lease = Lease(target_id, tenant_id, start, end, items, LeaseStatus.DRAFT, effective_policy)
                msg = f"Đã lưu {lease.id} (bản nháp)"

            self._lease_repo.save_lease(lease)
            self._bus.notify(DomainEvent("LEASE_SAVED", actor.role, msg, lease.id))
            self._uow.commit()
            return lease

    def change_lease_status(self, actor: ActorContext, lease_id: str, target_status: str) -> Lease:
        AuthGuard.require_staff_module(actor, "leases")
        with self._uow:
            lease = self._lease_repo.get_lease(lease_id)
            if not lease:
                raise NotFoundException("Không tìm thấy hợp đồng.")
            tenant = self._tenant_repo.get_tenant(lease.tenant)
            if not tenant or tenant.inactive:
                raise ConflictException("Khách thuê đã ngừng hoạt động.")

            has_overlap = self._has_lease_overlap(lease.id, lease.start, lease.end, [it.space for it in lease.items])
            state_obj = LeaseStateFactory.for_lease(lease)

            if target_status in (LeaseStatus.PENDING_APPROVAL.value,):
                next_st = state_obj.submit_or_sign(lease, actor.role, has_overlap)
            elif target_status == LeaseStatus.APPROVED.value:
                next_st = state_obj.approve(lease, actor.role, has_overlap)
            elif target_status == LeaseStatus.SIGNED.value:
                next_st = state_obj.sign(lease, actor.role, has_overlap)
            else:
                raise StateTransitionException("Chuyển trạng thái không hợp lệ.")

            self._lease_repo.save_lease(lease)
            self._bus.notify(DomainEvent("LEASE_STATUS_CHANGED", actor.role, f"Đã cập nhật {lease.id} → {next_st.value}", lease.id))
            self._uow.commit()
            return lease

    def return_lease_to_draft(self, actor: ActorContext, lease_id: str, reason: str) -> Lease:
        AuthGuard.require_staff_module(actor, "leases")
        AuthGuard.require_roles(actor, "admin", "manager")
        with self._uow:
            lease = self._lease_repo.get_lease(lease_id)
            if not lease:
                raise NotFoundException("Không tìm thấy hợp đồng.")
            lease.return_to_draft(reason)
            self._lease_repo.save_lease(lease)
            self._bus.notify(DomainEvent("LEASE_RETURNED", actor.role, f"Trả hợp đồng {lease.id} về sửa · {reason}", lease.id))
            self._uow.commit()
            return lease

    def cancel_lease(self, actor: ActorContext, lease_id: str, reason: str) -> Lease:
        AuthGuard.require_staff_module(actor, "leases")
        AuthGuard.require_roles(actor, "admin", "manager", "lease")
        with self._uow:
            lease = self._lease_repo.get_lease(lease_id)
            if not lease:
                raise NotFoundException("Không tìm thấy hợp đồng.")
            if any(m.lease == lease_id for m in self._meter_repo.list_readings()) or any(
                i.lease == lease_id for i in self._billing_repo.list_invoices()
            ):
                raise ConflictException("Hợp đồng đã phát sinh chỉ số hoặc hóa đơn; phải thanh lý.")
            lease.cancel(reason)
            self._lease_repo.save_lease(lease)
            self._bus.notify(DomainEvent("LEASE_CANCELLED", actor.role, f"Hủy hợp đồng {lease.id} · {reason}", lease.id))
            self._uow.commit()
            return lease

    def delete_draft_lease(self, actor: ActorContext, lease_id: str, reason: str) -> None:
        AuthGuard.require_staff_module(actor, "leases")
        AuthGuard.require_roles(actor, "admin", "lease")
        clean_reason = require_text(reason, "Lý do", 500)
        with self._uow:
            lease = self._lease_repo.get_lease(lease_id)
            if not lease or lease.status != LeaseStatus.DRAFT or lease.deposit > 0:
                raise StateTransitionException("Chỉ được xóa bản nháp chưa thu cọc.")
            if any(m.lease == lease_id for m in self._meter_repo.list_readings()) or any(
                i.lease == lease_id for i in self._billing_repo.list_invoices()
            ):
                raise ConflictException("Hợp đồng đã phát sinh nghiệp vụ.")
            for req in self._lease_repo.list_requests():
                if req.lease_id == lease_id:
                    req.unlink_lease(lease_id)
                    self._lease_repo.save_request(req)
            self._lease_repo.delete_lease(lease_id)
            self._bus.notify(DomainEvent("LEASE_DELETED", actor.role, f"Xóa bản nháp {lease_id} · {clean_reason}", lease_id))
            self._uow.commit()

    def collect_deposit(self, actor: ActorContext, lease_id: str) -> Lease:
        AuthGuard.require_staff_module(actor, "leases")
        AuthGuard.require_roles(actor, "admin", "bill")
        with self._uow:
            lease = self._lease_repo.get_lease(lease_id)
            if not lease:
                raise NotFoundException("Không tìm thấy hợp đồng.")
            tenant = self._tenant_repo.get_tenant(lease.tenant)
            if not tenant or tenant.inactive:
                raise ConflictException("Khách thuê đã ngừng hoạt động.")
            remaining = lease.required_deposit() - lease.deposit
            lease.collect_deposit(remaining, self._clock.today_iso())
            self._lease_repo.save_lease(lease)
            self._bus.notify(DomainEvent("DEPOSIT_COLLECTED", actor.role, f"Đã ghi nhận {remaining:,} ₫ tiền cọc {lease.id}", lease.id))
            self._uow.commit()
            return lease

    def _last_reading(self, lease_id: str, space_id: str) -> MeterReading | None:
        rank = {MeterReadingKind.OPEN: 0, MeterReadingKind.PERIOD: 1, MeterReadingKind.CLOSE: 2}
        matches = [m for m in self._meter_repo.list_readings() if m.lease == lease_id and m.space == space_id]
        if not matches:
            return None
        matches.sort(key=lambda r: (r.date, rank[r.kind]))
        return matches[-1]

    def handover(self, actor: ActorContext, lease_id: str, kind: str, handover_date: str, readings: dict[str, tuple[float, float]]) -> Lease:
        AuthGuard.require_staff_module(actor, "handover")
        AuthGuard.require_roles(actor, "admin", "lease")
        if kind not in ("OPEN", "CLOSE"):
            raise ValidationException("Loại biên bản bàn giao không hợp lệ.")
        is_open = kind == "OPEN"

        with self._uow:
            lease = self._lease_repo.get_lease(lease_id)
            if not lease:
                raise NotFoundException("Không tìm thấy hợp đồng.")
            if is_open:
                for other in self._lease_repo.list_leases():
                    if other.id != lease_id and other.status in (LeaseStatus.ACTIVE, LeaseStatus.CLOSING):
                        if any(it.space in {x.space for x in lease.items} for it in other.items):
                            raise ConflictException("Gian chưa hoàn tất bàn giao / thanh lý hợp đồng trước.")
                lease.handover_open(handover_date)
            else:
                lease.handover_close(handover_date)

            existing_ids = [m.id for m in self._meter_repo.list_readings()]
            for item in lease.items:
                if item.space not in readings:
                    raise ValidationException(f"Thiếu chỉ số bàn giao cho gian {item.space}.")
                e_val, w_val = readings[item.space]
                prev = self._last_reading(lease_id, item.space)
                if is_open and prev is not None:
                    raise ConflictException(f"Gian {item.space} đã có chỉ số mở.")
                if not is_open and (prev is None or prev.kind == MeterReadingKind.CLOSE):
                    raise ConflictException(f"Gian {item.space} thiếu chỉ số trước hoặc đã chốt đóng.")
                if prev and handover_date < prev.date:
                    raise ValidationException("Ngày bàn giao không được trước ngày ghi chỉ số gần nhất.")
                prev_e = prev.e1 if prev else 0.0
                prev_w = prev.w1 if prev else 0.0
                if e_val < prev_e or w_val < prev_w:
                    raise ValidationException("Chỉ số bàn giao không được nhỏ hơn chỉ số trước.")
                if not is_open:
                    if prev and prev.kind == MeterReadingKind.PERIOD and prev.month == handover_date[:7]:
                        if e_val != prev.e1 or w_val != prev.w1:
                            raise ConflictException("Kỳ đã chốt: đóng với cùng chỉ số.")
                    if prev and prev.month != handover_date[:7] and next_month(prev.month) != handover_date[:7]:
                        raise ConflictException("Cần ghi đủ chỉ số các kỳ còn thiếu trước khi trả mặt bằng.")
                    for inv in self._billing_repo.list_invoices():
                        if inv.lease == lease_id and inv.space == item.space and inv.month == handover_date[:7] and inv.status != InvoiceStatus.CANCELLED:
                            billed_to = inv.billed_to or handover_date
                            if handover_date < billed_to:
                                raise ConflictException("Ngày trả sớm hơn thời gian đã tính tiền. Cần hủy hóa đơn trước.")

                new_id = self._next_id("CS", existing_ids)
                existing_ids.append(new_id)
                reading = MeterReading(
                    reading_id=new_id,
                    lease_id=lease_id,
                    space_id=item.space,
                    kind=MeterReadingKind(kind),
                    month=handover_date[:7],
                    reading_date=handover_date,
                    e0=e_val if is_open else prev_e,
                    e1=e_val,
                    w0=w_val if is_open else prev_w,
                    w1=w_val,
                )
                self._meter_repo.save_reading(reading)

            self._lease_repo.save_lease(lease)
            action_label = "Nhận" if is_open else "Trả"
            self._bus.notify(DomainEvent("LEASE_HANDOVER", actor.role, f"{action_label} mặt bằng {lease_id} ({kind})", lease_id))
            self._uow.commit()
            return lease

    def settle_and_close_lease(self, actor: ActorContext, lease_id: str) -> Lease:
        AuthGuard.require_staff_module(actor, "handover")
        AuthGuard.require_roles(actor, "admin", "manager")
        with self._uow:
            lease = self._lease_repo.get_lease(lease_id)
            if not lease:
                raise NotFoundException("Không tìm thấy hợp đồng.")
            if lease.status != LeaseStatus.CLOSING:
                raise StateTransitionException("Hợp đồng phải ở trạng thái Chờ thanh lý.")
            if not lease.received or not lease.returned:
                raise ConflictException("Thiếu ngày nhận hoặc ngày trả mặt bằng.")

            months = months_between(lease.received, lease.returned)
            invoices = [i for i in self._billing_repo.list_invoices() if i.lease == lease_id and i.status != InvoiceStatus.CANCELLED]
            for it in lease.items:
                for m in months:
                    if not any(i.space == it.space and i.month == m for i in invoices):
                        raise ConflictException(f"Thiếu hóa đơn kỳ {m} cho gian {it.space}.")
                if not any(
                    r.lease == lease_id and r.space == it.space and r.kind == MeterReadingKind.CLOSE and r.date == lease.returned
                    for r in self._meter_repo.list_readings()
                ):
                    raise ConflictException("Thiếu chỉ số đóng đúng ngày trả mặt bằng.")

            paid_map: dict[str, int] = {}
            for rec in self._billing_repo.list_receipts():
                if not rec.voided:
                    for al in rec.allocations:
                        paid_map[al.invoice_id] = paid_map.get(al.invoice_id, 0) + al.amount
            outstanding = sum(max(0, i.total_amount() - paid_map.get(i.id, 0)) for i in invoices)
            if outstanding > 0:
                raise ConflictException(f"Hợp đồng còn công nợ {outstanding:,} ₫.")
            inv_ids = {i.id for i in invoices}
            if any(c.status == "Chờ duyệt" and c.invoice in inv_ids for c in self._billing_repo.list_claims()):
                raise ConflictException("Còn báo thanh toán chờ đối chiếu.")

            lease.settle_and_close(self._clock.today_iso())
            for inv in invoices:
                inv.lock()
                self._billing_repo.save_invoice(inv)
            self._lease_repo.save_lease(lease)
            self._bus.notify(DomainEvent("LEASE_CLOSED", actor.role, f"Đã quyết toán & đóng {lease_id}", lease_id))
            self._uow.commit()
            return lease

    # --- Public Requests & Tenant Renewals ---
    def submit_public_request(self, data: dict) -> LeaseRequest:
        space_id = data.get("space", "")
        with self._uow:
            sp = self._space_repo.get_space(space_id)
            if not sp or self.space_availability(sp)[1] != "free":
                raise ConflictException("Gian không còn trống. Vui lòng chọn gian khác.")
            expected = data.get("date", "")
            if expected < self._clock.today_iso():
                raise ValidationException("Ngày dự kiến không được trước mốc ngày hiện tại.")
            email_l = (data.get("email") or "").strip().lower()
            for r in self._lease_repo.list_requests():
                if r.space == space_id and r.email.lower() == email_l and r.status in ("Chờ duyệt", "Đã duyệt") and not r.lease_id:
                    raise ConflictException(f"Bạn đã có hồ sơ {r.id} đang xử lý cho gian này.")
            new_id = self._next_id("DK", [r.id for r in self._lease_repo.list_requests()])
            req = LeaseRequest(
                request_id=new_id,
                space_id=space_id,
                brand_name=data.get("name", ""),
                industry=data.get("industry", ""),
                contact_name=data.get("contact", ""),
                email=data.get("email", ""),
                phone=data.get("phone", ""),
                expected_date=expected,
                detail=data.get("detail", ""),
            )
            self._lease_repo.save_request(req)
            self._bus.notify(DomainEvent("REQUEST_SUBMITTED", "public", f"Đã gửi hồ sơ đăng ký thuê {req.id}", req.id))
            self._uow.commit()
            return req

    def withdraw_public_request(self, request_id: str, email: str, reason: str) -> LeaseRequest:
        with self._uow:
            req = self._lease_repo.get_request(request_id)
            if not req or req.email.lower() != (email or "").strip().lower():
                raise NotFoundException("Hồ sơ không khớp email.")
            req.withdraw(reason)
            self._lease_repo.save_request(req)
            self._bus.notify(DomainEvent("REQUEST_WITHDRAWN", "public", f"Rút đăng ký {req.id}", req.id))
            self._uow.commit()
            return req

    def process_application(self, actor: ActorContext, request_id: str, status: str, reply: str) -> LeaseRequest:
        AuthGuard.require_staff_module(actor, "applications")
        with self._uow:
            req = self._lease_repo.get_request(request_id)
            if not req:
                raise NotFoundException("Không tìm thấy hồ sơ đăng ký.")
            if status == RequestStatus.APPROVED.value:
                sp = self._space_repo.get_space(req.space)
                if not sp or sp.off:
                    raise ConflictException("Gian không còn khả dụng.")
            req.decide(status, reply)
            self._lease_repo.save_request(req)
            self._bus.notify(DomainEvent("REQUEST_PROCESSED", actor.role, f"Đã xử lý {req.id}", req.id))
            self._uow.commit()
            return req

    def convert_application_to_lease(self, actor: ActorContext, request_id: str, tax: str, start: str, end: str) -> Lease:
        AuthGuard.require_staff_module(actor, "applications")
        AuthGuard.require_roles(actor, "admin", "lease")
        require_date_range(start, end)
        with self._uow:
            req = self._lease_repo.get_request(request_id)
            if not req:
                raise NotFoundException("Không tìm thấy hồ sơ đăng ký.")
            sp = self._space_repo.get_space(req.space)
            if not sp or sp.off:
                raise ConflictException("Gian không còn khả dụng.")
            if self._has_lease_overlap("", start, end, [sp.id]):
                raise ConflictException("Gian không khả dụng hoặc lịch thuê bị trùng.")

            tenant = self._tenant_repo.find_by_tax_code(tax.strip())
            if tenant and tenant.inactive:
                raise ConflictException("Tài khoản khách thuê đã ngừng hoạt động.")
            if not tenant:
                tid = self._next_id("K", [t.id for t in self._tenant_repo.list_tenants()])
                tenant = Tenant(
                    tenant_id=tid,
                    name=req.name,
                    tax=tax,
                    industry=req.industry,
                    email=req.email,
                    contact_name=req.contact,
                    phone=req.phone,
                )
                self._tenant_repo.save_tenant(tenant)
                pw_hash, salt = self._hasher.hash_password(self._default_tenant_password)
                self._user_repo.save_user(
                    UserAccount(f"U_{tid}", f"tenant_{tid.lower()}", pw_hash, salt, UserRole.TENANT, tenant.name, tid)
                )

            lid = self._next_id("HD", [l.id for l in self._lease_repo.list_leases()])
            rent = self._pricing.resolve("standard").compute_monthly_rent(sp)
            lease = Lease(lid, tenant.id, start, end, [LeaseItem(sp.id, sp.area, rent)], LeaseStatus.DRAFT, "standard")
            req.link_lease(lid)
            self._lease_repo.save_lease(lease)
            self._lease_repo.save_request(req)
            self._bus.notify(DomainEvent("APPLICATION_CONVERTED", actor.role, f"Đã tạo {lid} từ {req.id}", lid))
            self._uow.commit()
            return lease

    def submit_renewal(self, actor: ActorContext, lease_id: str, req_type: str, target_date: str, detail: str) -> RenewalRequest:
        tid = AuthGuard.require_tenant(actor)
        with self._uow:
            lease = self._lease_repo.get_lease(lease_id)
            if not lease or lease.tenant != tid or lease.status != LeaseStatus.ACTIVE:
                raise ConflictException("Hợp đồng không thuộc tài khoản hoặc không còn hiệu lực.")
            if any(r.lease == lease_id and r.status == "Mới" for r in self._lease_repo.list_renewals()):
                raise ConflictException("Hợp đồng đã có yêu cầu đang chờ xử lý.")
            if target_date < self._clock.today_iso() or target_date < lease.start:
                raise ValidationException("Ngày mong muốn không hợp lệ.")
            if req_type == "Gia hạn" and target_date < lease.end:
                raise ValidationException("Ngày gia hạn phải từ ngày kết thúc hợp đồng hiện tại.")
            if req_type == "Trả mặt bằng" and target_date > lease.end:
                raise ValidationException("Ngày trả mặt bằng phải nằm trong thời hạn hợp đồng.")
            rid = self._next_id("YHD", [r.id for r in self._lease_repo.list_renewals()])
            renewal = RenewalRequest(rid, lease_id, tid, req_type, target_date, detail)
            self._lease_repo.save_renewal(renewal)
            self._bus.notify(DomainEvent("RENEWAL_SUBMITTED", "tenant", f"Đã gửi yêu cầu hợp đồng {lease_id}", rid))
            self._uow.commit()
            return renewal

    def withdraw_renewal(self, actor: ActorContext, renewal_id: str, reason: str) -> RenewalRequest:
        tid = AuthGuard.require_tenant(actor)
        with self._uow:
            renewal = self._lease_repo.get_renewal(renewal_id)
            if not renewal or renewal.tenant != tid:
                raise NotFoundException("Yêu cầu không tồn tại.")
            renewal.withdraw(reason)
            self._lease_repo.save_renewal(renewal)
            self._bus.notify(DomainEvent("RENEWAL_WITHDRAWN", "tenant", f"Đã rút {renewal_id}", renewal_id))
            self._uow.commit()
            return renewal

    def process_renewal(self, actor: ActorContext, renewal_id: str, status: str, reply: str) -> RenewalRequest:
        AuthGuard.require_staff_module(actor, "renewals")
        with self._uow:
            renewal = self._lease_repo.get_renewal(renewal_id)
            if not renewal:
                raise NotFoundException("Không tìm thấy yêu cầu hợp đồng.")
            renewal.process(status, reply)
            self._lease_repo.save_renewal(renewal)
            self._bus.notify(DomainEvent("RENEWAL_PROCESSED", actor.role, f"Đã xử lý {renewal_id}", renewal_id))
            self._uow.commit()
            return renewal
