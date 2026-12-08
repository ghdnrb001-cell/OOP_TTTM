"""[Shared & Operations - BLL] Maintenance 7-step Workflow, Marketing, Events, Feedback & Inbox."""
from __future__ import annotations

from ..domain.date_utils import require_email, require_text
from ..domain.entities_operations import (
    EventRegistration,
    InboxNotification,
    MaintenanceTicket,
    MallEvent,
    MallNotice,
    Promotion,
    VisitorFeedback,
)
from ..domain.enums import EventStatus, LeaseStatus, PromoStatus, TicketPriority, TicketStatus
from ..domain.exceptions import ConflictException, NotFoundException, StateTransitionException, UnauthorizedRoleException, ValidationException
from ..domain.interfaces import (
    DomainEvent,
    IClock,
    ILeaseRepository,
    INotificationSubject,
    IOperationsRepository,
    ISpaceRepository,
    ITenantRepository,
    IUnitOfWork,
)
from .security import ActorContext, AuthGuard

STAFF_ACTOR_NAMES = {
    "reception": "Lê Minh · Lễ tân kỹ thuật",
    "coordinator": "Nguyễn Hà · Điều phối FM",
    "tech": "Trần An · Kỹ thuật viên",
    "supervisor": "Phạm Linh · Giám sát vận hành",
}
ROLE_TO_STAGE = {"cskh": "reception", "fmcoord": "coordinator", "tech": "tech", "supervisor": "supervisor"}


class OperationsService:
    """Handles maintenance tickets, promotions, events, feedback, notices, and inbox."""

    def __init__(
        self,
        ops_repo: IOperationsRepository,
        lease_repo: ILeaseRepository,
        space_repo: ISpaceRepository,
        tenant_repo: ITenantRepository,
        uow: IUnitOfWork,
        clock: IClock,
        event_bus: INotificationSubject,
    ) -> None:
        self._ops_repo = ops_repo
        self._lease_repo = lease_repo
        self._space_repo = space_repo
        self._tenant_repo = tenant_repo
        self._uow = uow
        self._clock = clock
        self._bus = event_bus

    @staticmethod
    def _next_id(prefix: str, existing_ids: list[str]) -> str:
        max_n = 0
        for item in existing_ids:
            digits = "".join(ch for ch in item if ch.isdigit())
            if digits:
                max_n = max(max_n, int(digits))
        return f"{prefix}{max_n + 1:03d}"

    def _tenant_owned_spaces(self, tenant_id: str) -> set[str]:
        spaces: set[str] = set()
        for l in self._lease_repo.list_leases():
            if l.tenant == tenant_id and l.status in (LeaseStatus.SIGNED, LeaseStatus.ACTIVE, LeaseStatus.CLOSING):
                for it in l.items:
                    spaces.add(it.space)
        return spaces

    def _public_store_spaces(self, tenant_id: str) -> set[str]:
        as_of = self._clock.today_iso()
        spaces: set[str] = set()
        tenant = self._tenant_repo.get_tenant(tenant_id)
        if not tenant or tenant.inactive:
            return spaces
        for l in self._lease_repo.list_leases():
            if (
                l.tenant == tenant_id
                and l.status == LeaseStatus.ACTIVE
                and l.start <= as_of <= l.end
                and l.received
                and l.received <= as_of
                and (not l.returned or l.returned > as_of)
            ):
                for it in l.items:
                    sp = self._space_repo.get_space(it.space)
                    if sp and not sp.off:
                        spaces.add(sp.id)
        return spaces

    # --- Maintenance 7-step Workflow ---
    def create_ticket(self, actor: ActorContext, space_id: str, category: str, priority: str, subject: str, detail: str) -> MaintenanceTicket:
        tid = AuthGuard.require_tenant(actor)
        with self._uow:
            if space_id not in self._tenant_owned_spaces(tid):
                raise UnauthorizedRoleException("Gian hàng không thuộc tài khoản đang đăng nhập.")
            tenant = self._tenant_repo.get_tenant(tid)
            tenant_name = tenant.name if tenant else tid
            yc_id = self._next_id("YC", [t.id for t in self._ops_repo.list_tickets()])
            ticket = MaintenanceTicket(
                ticket_id=yc_id,
                tenant_id=tid,
                space_id=space_id,
                subject=subject,
                detail=detail,
                category=category,
                priority=TicketPriority(priority),
                status=TicketStatus.NEW,
                reply="Đang chờ lễ tân kỹ thuật tiếp nhận.",
            )
            ticket._record(TicketStatus.NEW, tenant_name, "Đang chờ lễ tân kỹ thuật tiếp nhận.", self._clock.now_display())
            self._ops_repo.save_ticket(ticket)
            self._bus.notify(DomainEvent("TICKET_CREATED", "tenant", f"{yc_id} · Mới", yc_id))
            self._uow.commit()
            return ticket

    def process_ticket_staff(
        self,
        actor: ActorContext,
        ticket_id: str,
        actor_stage: str,
        note: str,
        technician_choice: str = "",
        active_technician: str = "",
    ) -> MaintenanceTicket:
        AuthGuard.require_staff_module(actor, "support")
        if actor.role != "admin" and ROLE_TO_STAGE.get(actor.role) != actor_stage:
            raise UnauthorizedRoleException("Hàng đợi không thuộc chức trách của vai trò này.")
        with self._uow:
            ticket = self._ops_repo.get_ticket(ticket_id)
            if not ticket:
                raise NotFoundException("Không tìm thấy phiếu bảo trì.")
            if actor_stage == "tech":
                tech_name = actor.technician_name or active_technician or STAFF_ACTOR_NAMES["tech"]
                if ticket.technician != tech_name:
                    raise UnauthorizedRoleException("Phiếu không thuộc kỹ thuật viên hiện tại.")
                person = tech_name
            else:
                person = STAFF_ACTOR_NAMES.get(actor_stage, actor.role)
            ticket.advance_staff(actor_stage, person, note, self._clock.now_display(), technician_choice)
            self._ops_repo.save_ticket(ticket)
            self._bus.notify(DomainEvent("TICKET_UPDATED", actor.role, f"{ticket.id} · {ticket.status.value}", ticket.id))
            self._uow.commit()
            return ticket

    def reject_ticket_inspection(self, actor: ActorContext, ticket_id: str, reason: str) -> MaintenanceTicket:
        AuthGuard.require_staff_module(actor, "support")
        AuthGuard.require_roles(actor, "admin", "supervisor")
        with self._uow:
            ticket = self._ops_repo.get_ticket(ticket_id)
            if not ticket:
                raise NotFoundException("Không tìm thấy phiếu bảo trì.")
            ticket.reject_inspection(STAFF_ACTOR_NAMES["supervisor"], reason, self._clock.now_display())
            self._ops_repo.save_ticket(ticket)
            self._bus.notify(DomainEvent("TICKET_INSPECTION_REJECTED", actor.role, f"{ticket.id} · Đang xử lý", ticket.id))
            self._uow.commit()
            return ticket

    def tenant_ticket_action(self, actor: ActorContext, ticket_id: str, action: str, note: str) -> MaintenanceTicket:
        tid = AuthGuard.require_tenant(actor)
        with self._uow:
            ticket = self._ops_repo.get_ticket(ticket_id)
            if not ticket or ticket.tenant != tid:
                raise NotFoundException("Không tìm thấy phiếu bảo trì thuộc tài khoản.")
            tenant = self._tenant_repo.get_tenant(tid)
            tenant_name = tenant.name if tenant else tid
            if action == "accept":
                ticket.tenant_accept(tenant_name, note, self._clock.now_display())
            elif action == "reject":
                ticket.tenant_reject_handover(tenant_name, note, self._clock.now_display())
            elif action == "cancel":
                ticket.tenant_cancel(tenant_name, note, self._clock.now_display())
            else:
                raise ValidationException("Thao tác không hợp lệ.")
            self._ops_repo.save_ticket(ticket)
            self._bus.notify(DomainEvent("TICKET_TENANT_ACTION", "tenant", f"{ticket.id} · {ticket.status.value}", ticket.id))
            self._uow.commit()
            return ticket

    # --- Promotions ---
    def save_tenant_promo(self, actor: ActorContext, promo_id: str | None, space_id: str, title: str, detail: str, end_date: str) -> Promotion:
        tid = AuthGuard.require_tenant(actor)
        as_of = self._clock.today_iso()
        with self._uow:
            if space_id not in self._public_store_spaces(tid):
                raise ConflictException("Cửa hàng không còn hoạt động hoặc không thuộc tài khoản.")
            if promo_id:
                promo = self._ops_repo.get_promo(promo_id)
                if not promo or promo.tenant != tid:
                    raise NotFoundException("Không tìm thấy ưu đãi.")
                promo.update_pending(space_id, title, detail, end_date, as_of)
                msg = f"Đã sửa ưu đãi {promo.id}"
            else:
                if end_date < as_of:
                    raise ValidationException("Ngày kết thúc phải từ ngày hiện tại.")
                pid = self._next_id("KM", [p.id for p in self._ops_repo.list_promos()])
                promo = Promotion(pid, tid, title, detail, end_date, PromoStatus.PENDING, space_id)
                msg = f"Đã gửi khuyến mãi {pid} để kiểm duyệt"
            self._ops_repo.save_promo(promo)
            self._bus.notify(DomainEvent("PROMO_SAVED", "tenant", msg, promo.id))
            self._uow.commit()
            return promo

    def withdraw_tenant_promo(self, actor: ActorContext, promo_id: str, reason: str) -> Promotion:
        tid = AuthGuard.require_tenant(actor)
        with self._uow:
            promo = self._ops_repo.get_promo(promo_id)
            if not promo or promo.tenant != tid:
                raise NotFoundException("Không tìm thấy ưu đãi.")
            promo.withdraw(reason)
            self._ops_repo.save_promo(promo)
            self._bus.notify(DomainEvent("PROMO_WITHDRAWN", "tenant", f"Đã rút {promo_id}", promo_id))
            self._uow.commit()
            return promo

    def moderate_promo(self, actor: ActorContext, promo_id: str, status: str, reply: str) -> Promotion:
        AuthGuard.require_staff_module(actor, "marketing")
        with self._uow:
            promo = self._ops_repo.get_promo(promo_id)
            if not promo:
                raise NotFoundException("Không tìm thấy ưu đãi.")
            if status == PromoStatus.APPROVED.value:
                active_spaces = self._public_store_spaces(promo.tenant)
                if not active_spaces or (promo.space_id and promo.space_id not in active_spaces):
                    raise ConflictException("Không có cửa hàng áp dụng đang hoạt động trên sơ đồ.")
            promo.moderate(status, reply, self._clock.today_iso())
            self._ops_repo.save_promo(promo)
            self._bus.notify(DomainEvent("PROMO_MODERATED", actor.role, f"Đã cập nhật {promo_id}", promo_id))
            self._uow.commit()
            return promo

    def revoke_promo(self, actor: ActorContext, promo_id: str, reason: str) -> Promotion:
        AuthGuard.require_staff_module(actor, "marketing")
        with self._uow:
            promo = self._ops_repo.get_promo(promo_id)
            if not promo:
                raise NotFoundException("Không tìm thấy ưu đãi.")
            promo.revoke(reason)
            self._ops_repo.save_promo(promo)
            self._bus.notify(DomainEvent("PROMO_REVOKED", actor.role, f"Ngừng ưu đãi {promo_id}", promo_id))
            self._uow.commit()
            return promo

    # --- Events & Notices ---
    def save_event(self, actor: ActorContext, event_id: str | None, title: str, event_date: str, place: str, detail: str, capacity: int, status: str) -> MallEvent:
        AuthGuard.require_staff_module(actor, "eventsAdmin")
        as_of = self._clock.today_iso()
        with self._uow:
            if event_id:
                ev = self._ops_repo.get_event(event_id)
                if not ev:
                    raise NotFoundException("Không tìm thấy sự kiện.")
                regs = [r for r in self._ops_repo.list_registrations() if r.event == event_id]
                if capacity < len(regs):
                    raise ConflictException("Sức chứa phải đủ số người đã đăng ký.")
                ev.update_draft(title, event_date, place, detail, capacity, status, as_of)
            else:
                if status not in (EventStatus.DRAFT.value, EventStatus.PUBLIC.value):
                    raise ValidationException("Trạng thái sự kiện không hợp lệ.")
                if status == EventStatus.PUBLIC.value and event_date < as_of:
                    raise ValidationException("Ngày sự kiện đã qua.")
                eid = self._next_id("SK", [x.id for x in self._ops_repo.list_events()])
                ev = MallEvent(eid, title, event_date, place, detail, capacity, EventStatus(status))
            self._ops_repo.save_event(ev)
            self._bus.notify(DomainEvent("EVENT_SAVED", actor.role, f"Đã lưu sự kiện {ev.id}", ev.id))
            self._uow.commit()
            return ev

    def delete_draft_event(self, actor: ActorContext, event_id: str, reason: str) -> None:
        AuthGuard.require_staff_module(actor, "eventsAdmin")
        clean_reason = require_text(reason, "Lý do xóa", 500)
        with self._uow:
            ev = self._ops_repo.get_event(event_id)
            if not ev or ev.status != EventStatus.DRAFT or any(r.event == event_id for r in self._ops_repo.list_registrations()):
                raise StateTransitionException("Sự kiện đã công khai hoặc có đăng ký: chỉ được hủy.")
            self._ops_repo.delete_event(event_id)
            self._bus.notify(DomainEvent("EVENT_DELETED", actor.role, f"Xóa sự kiện {event_id} · {clean_reason}", event_id))
            self._uow.commit()

    def cancel_event(self, actor: ActorContext, event_id: str, reason: str) -> MallEvent:
        AuthGuard.require_staff_module(actor, "eventsAdmin")
        with self._uow:
            ev = self._ops_repo.get_event(event_id)
            if not ev:
                raise NotFoundException("Không tìm thấy sự kiện.")
            ev.cancel(reason)
            self._ops_repo.save_event(ev)
            nid = self._next_id("TB", [n.id for n in self._ops_repo.list_notices()])
            notice = MallNotice(nid, f"Hủy sự kiện: {ev.title}", reason, "Tất cả", self._clock.today_iso())
            self._ops_repo.save_notice(notice)
            self._bus.notify(DomainEvent("EVENT_CANCELLED", actor.role, f"Hủy sự kiện {event_id}", event_id))
            self._uow.commit()
            return ev

    def register_event(self, event_id: str, name: str, email: str) -> EventRegistration:
        as_of = self._clock.today_iso()
        clean_email = require_email(email)
        with self._uow:
            ev = self._ops_repo.get_event(event_id)
            if not ev or ev.status != EventStatus.PUBLIC or ev.date < as_of:
                raise ConflictException("Sự kiện đã đóng đăng ký.")
            regs = [r for r in self._ops_repo.list_registrations() if r.event == event_id]
            if len(regs) >= ev.capacity:
                raise ConflictException("Sự kiện đã hết chỗ.")
            if any(r.email.lower() == clean_email.lower() for r in regs):
                raise ConflictException("Email đã đăng ký sự kiện này.")
            rid = self._next_id("REG", [r.id for r in self._ops_repo.list_registrations()])
            reg = EventRegistration(rid, event_id, name, clean_email)
            self._ops_repo.save_registration(reg)
            self._bus.notify(DomainEvent("EVENT_REGISTERED", "public", "Đăng ký sự kiện thành công", rid))
            self._uow.commit()
            return reg

    def create_notice(self, actor: ActorContext, target: str, title: str, detail: str) -> MallNotice:
        AuthGuard.require_staff_module(actor, "eventsAdmin")
        valid_targets = {"Tất cả", "Khách tham quan", "Người thuê"} | {t.id for t in self._tenant_repo.list_tenants() if not t.inactive}
        if target not in valid_targets:
            raise ValidationException("Đối tượng nhận thông báo không hợp lệ.")
        with self._uow:
            nid = self._next_id("TB", [n.id for n in self._ops_repo.list_notices()])
            notice = MallNotice(nid, title, detail, target, self._clock.today_iso())
            self._ops_repo.save_notice(notice)
            self._bus.notify(DomainEvent("NOTICE_CREATED", actor.role, "Đã gửi thông báo", nid))
            self._uow.commit()
            return notice

    def withdraw_notice(self, actor: ActorContext, notice_id: str, reason: str) -> MallNotice:
        AuthGuard.require_staff_module(actor, "eventsAdmin")
        with self._uow:
            notice = self._ops_repo.get_notice(notice_id)
            if not notice:
                raise NotFoundException("Không tìm thấy thông báo.")
            notice.withdraw(reason)
            self._ops_repo.save_notice(notice)
            self._bus.notify(DomainEvent("NOTICE_WITHDRAWN", actor.role, f"Thu hồi {notice_id}", notice_id))
            self._uow.commit()
            return notice

    # --- Feedback ---
    def submit_feedback(self, name: str, email: str, fb_type: str, space_id: str, rating: int, detail: str) -> VisitorFeedback:
        with self._uow:
            if space_id != "TTTM" and not self._space_repo.get_space(space_id):
                raise ValidationException("Cửa hàng hoặc khu vực không tồn tại.")
            fid = self._next_id("PA", [f.id for f in self._ops_repo.list_feedback()])
            fb = VisitorFeedback(fid, name, email, fb_type, space_id, rating, detail)
            self._ops_repo.save_feedback(fb)
            self._bus.notify(DomainEvent("FEEDBACK_SUBMITTED", "public", f"Đã gửi phản hồi {fid}", fid))
            self._uow.commit()
            return fb

    def respond_feedback(self, actor: ActorContext, feedback_id: str, status: str, reply: str) -> VisitorFeedback:
        AuthGuard.require_staff_module(actor, "reviews")
        actor_label = {"admin": "Quản trị hệ thống", "cskh": "CSKH / tiếp nhận"}.get(actor.role, actor.role)
        with self._uow:
            fb = self._ops_repo.get_feedback(feedback_id)
            if not fb:
                raise NotFoundException("Phản hồi không còn tồn tại.")
            fb.respond(status, reply, actor_label, self._clock.now_iso())
            self._ops_repo.save_feedback(fb)
            self._bus.notify(DomainEvent("FEEDBACK_RESPONDED", actor.role, f"Đã cập nhật {feedback_id}", feedback_id))
            self._uow.commit()
            return fb

    def mark_inbox_read(self, recipient: str, note_key: str | None = None, items: list[dict] | None = None) -> None:
        with self._uow:
            if items:
                for it in items:
                    self._ops_repo.upsert_inbox(
                        InboxNotification(
                            recipient=recipient,
                            key=str(it.get("key", "")),
                            title=str(it.get("title", "")),
                            detail=str(it.get("detail", "")),
                            dest=str(it.get("dest", "")),
                            tag=str(it.get("tag", "")),
                            ref=str(it.get("ref", "")),
                            actor=str(it.get("actor", "")),
                            read=True,
                            at=str(it.get("at", "") or self._clock.now_iso()),
                        )
                    )
            else:
                self._ops_repo.mark_inbox_read(recipient, note_key)
            self._uow.commit()
