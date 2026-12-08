"""[Shared & Operations] Auth, Maintenance 7-step Workflow, Marketing & Inbox Entities."""
from __future__ import annotations

from .date_utils import require_date, require_email, require_text
from .enums import EventStatus, FeedbackStatus, PromoStatus, TicketPriority, TicketStatus, UserRole
from .exceptions import ConflictException, StateTransitionException, ValidationException

VALID_TICKET_CATEGORIES = ("Điện", "Nước", "Điều hòa", "Nội thất", "Khác")
VALID_FEEDBACK_TYPES = ("Đánh giá cửa hàng", "Phản ánh dịch vụ", "Góp ý chung")
TECHNICIAN_ROSTER = (
    "Trần An · Kỹ thuật viên",
    "Vũ Bình · Kỹ thuật điện",
    "Đỗ Lan · Kỹ thuật nước",
)


class UserAccount:
    """RBAC user account storing salted PBKDF2 hash (never plaintext)."""

    def __init__(
        self,
        user_id: str,
        username: str,
        password_hash: str,
        salt: str,
        role: UserRole | str,
        display_name: str = "",
        tenant_id: str | None = None,
        technician_name: str = "",
        active: bool = True,
    ) -> None:
        self._id = user_id
        self._username = require_text(username, "Tên đăng nhập", 64)
        self._password_hash = require_text(password_hash, "Hash mật khẩu", 256)
        self._salt = require_text(salt, "Salt", 128)
        self._role = UserRole(role)
        self._display_name = display_name or username
        self._tenant_id = tenant_id
        self._technician_name = technician_name or ""
        self._active = bool(active)

    @property
    def id(self) -> str:
        return self._id

    @property
    def username(self) -> str:
        return self._username

    @property
    def password_hash(self) -> str:
        return self._password_hash

    @property
    def salt(self) -> str:
        return self._salt

    @property
    def role(self) -> UserRole:
        return self._role

    @property
    def display_name(self) -> str:
        return self._display_name

    @property
    def tenant_id(self) -> str | None:
        return self._tenant_id

    @property
    def technician_name(self) -> str:
        return self._technician_name

    @property
    def active(self) -> bool:
        return self._active


class TicketHistoryEntry:
    """Immutable maintenance workflow audit entry."""

    def __init__(self, at: str, person: str, status: TicketStatus | str, detail: str) -> None:
        self._at = at
        self._person = person
        self._status = TicketStatus(status)
        self._detail = detail

    @property
    def at(self) -> str:
        return self._at

    @property
    def person(self) -> str:
        return self._person

    @property
    def status(self) -> TicketStatus:
        return self._status

    @property
    def detail(self) -> str:
        return self._detail


class MaintenanceTicket:
    """7-stage maintenance workflow entity enforcing strict state & actor guards."""

    def __init__(
        self,
        ticket_id: str,
        tenant_id: str,
        space_id: str,
        subject: str,
        detail: str,
        category: str = "Điều hòa",
        priority: TicketPriority | str = TicketPriority.NORMAL,
        status: TicketStatus | str = TicketStatus.NEW,
        reply: str = "",
        receiver: str = "",
        coordinator: str = "",
        technician: str = "",
        supervisor: str = "",
        history: list[TicketHistoryEntry] | None = None,
    ) -> None:
        if category not in VALID_TICKET_CATEGORIES:
            raise ValidationException("Nhóm sự cố không hợp lệ.")
        self._id = ticket_id
        self._tenant = tenant_id
        self._space = space_id
        self._subject = require_text(subject, "Tiêu đề", 160)
        self._detail = require_text(detail, "Mô tả sự cố", 2000, multiline=True)
        self._category = category
        self._priority = TicketPriority(priority)
        self._status = TicketStatus(status)
        self._reply = reply or ""
        self._receiver = receiver or ""
        self._coordinator = coordinator or ""
        self._technician = technician or ""
        self._supervisor = supervisor or ""
        self._history: list[TicketHistoryEntry] = list(history or [])

    @property
    def id(self) -> str:
        return self._id

    @property
    def tenant(self) -> str:
        return self._tenant

    @property
    def space(self) -> str:
        return self._space

    @property
    def subject(self) -> str:
        return self._subject

    @property
    def detail(self) -> str:
        return self._detail

    @property
    def category(self) -> str:
        return self._category

    @property
    def priority(self) -> TicketPriority:
        return self._priority

    @property
    def status(self) -> TicketStatus:
        return self._status

    @property
    def reply(self) -> str:
        return self._reply

    @property
    def receiver(self) -> str:
        return self._receiver

    @property
    def coordinator(self) -> str:
        return self._coordinator

    @property
    def technician(self) -> str:
        return self._technician

    @property
    def supervisor(self) -> str:
        return self._supervisor

    @property
    def history(self) -> tuple[TicketHistoryEntry, ...]:
        return tuple(self._history)

    def _record(self, next_status: TicketStatus, person: str, detail: str, at: str) -> None:
        clean_detail = require_text(detail, "Ghi chú", 2000, multiline=True)
        self._status = next_status
        self._reply = clean_detail
        self._history.insert(0, TicketHistoryEntry(at=at, person=person, status=next_status, detail=clean_detail))

    def advance_staff(self, actor_stage: str, person: str, note: str, at: str, technician_choice: str = "") -> None:
        if actor_stage == "reception":
            if self._status != TicketStatus.NEW:
                raise StateTransitionException("Phiếu không ở trạng thái Mới.")
            self._receiver = person
            self._record(TicketStatus.RECEIVED, person, note, at)
        elif actor_stage == "coordinator":
            if self._status != TicketStatus.RECEIVED:
                raise StateTransitionException("Phiếu chưa ở trạng thái Đã tiếp nhận.")
            if technician_choice not in TECHNICIAN_ROSTER:
                raise ValidationException("Kỹ thuật viên không hợp lệ.")
            self._coordinator = person
            self._technician = technician_choice
            self._record(TicketStatus.ASSIGNED, person, note, at)
        elif actor_stage == "tech":
            if self._status == TicketStatus.ASSIGNED:
                self._record(TicketStatus.IN_PROGRESS, person, note, at)
            elif self._status == TicketStatus.IN_PROGRESS:
                self._record(TicketStatus.PENDING_INSPECTION, person, note, at)
            else:
                raise StateTransitionException("Phiếu không thuộc bước xử lý kỹ thuật.")
        elif actor_stage == "supervisor":
            if self._status != TicketStatus.PENDING_INSPECTION:
                raise StateTransitionException("Phiếu chưa chờ nghiệm thu.")
            self._supervisor = person
            self._record(TicketStatus.PENDING_HANDOVER, person, note, at)
        else:
            raise StateTransitionException("Hàng đợi xử lý không hợp lệ.")

    def reject_inspection(self, supervisor_name: str, reason: str, at: str) -> None:
        if self._status != TicketStatus.PENDING_INSPECTION:
            raise StateTransitionException("Phiếu không ở trạng thái Chờ nghiệm thu.")
        self._supervisor = supervisor_name
        self._record(TicketStatus.IN_PROGRESS, supervisor_name, f"Nghiệm thu không đạt: {require_text(reason, 'Lý do', 500)}", at)

    def tenant_accept(self, tenant_name: str, note: str, at: str) -> None:
        if self._status != TicketStatus.PENDING_HANDOVER:
            raise StateTransitionException("Phiếu chưa chờ bàn giao.")
        self._record(TicketStatus.COMPLETED, tenant_name, note, at)

    def tenant_reject_handover(self, tenant_name: str, reason: str, at: str) -> None:
        if self._status != TicketStatus.PENDING_HANDOVER:
            raise StateTransitionException("Phiếu chưa chờ bàn giao.")
        self._record(TicketStatus.IN_PROGRESS, tenant_name, f"Không đồng ý nhận bàn giao: {require_text(reason, 'Lý do', 500)}", at)

    def tenant_cancel(self, tenant_name: str, reason: str, at: str) -> None:
        if self._status != TicketStatus.NEW:
            raise StateTransitionException("Chỉ hủy khi chưa được tiếp nhận.")
        self._record(TicketStatus.CANCELLED, tenant_name, reason, at)


class Promotion:
    """Tenant promotional campaign moderated by Marketing."""

    def __init__(
        self,
        promo_id: str,
        tenant_id: str,
        title: str,
        detail: str,
        end_date: str,
        status: PromoStatus | str = PromoStatus.PENDING,
        space_id: str | None = None,
        reply: str = "",
        revision: int = 0,
    ) -> None:
        self._id = promo_id
        self._tenant = tenant_id
        self._space_id = space_id or None
        self._title = require_text(title, "Tiêu đề ưu đãi", 160)
        self._detail = require_text(detail, "Nội dung ưu đãi", 2000, multiline=True)
        self._end = require_date(end_date, "Ngày kết thúc")
        self._status = PromoStatus(status)
        self._reply = reply or ""
        self._revision = int(revision)

    @property
    def id(self) -> str:
        return self._id

    @property
    def tenant(self) -> str:
        return self._tenant

    @property
    def space_id(self) -> str | None:
        return self._space_id

    @property
    def title(self) -> str:
        return self._title

    @property
    def detail(self) -> str:
        return self._detail

    @property
    def end(self) -> str:
        return self._end

    @property
    def status(self) -> PromoStatus:
        return self._status

    @property
    def reply(self) -> str:
        return self._reply

    @property
    def revision(self) -> int:
        return self._revision

    def update_pending(self, space_id: str, title: str, detail: str, end_date: str, as_of: str) -> None:
        if self._status != PromoStatus.PENDING:
            raise StateTransitionException("Chỉ sửa ưu đãi đang chờ duyệt.")
        require_date(end_date, "Ngày kết thúc")
        if end_date < as_of:
            raise ValidationException("Ngày kết thúc không được trong quá khứ.")
        self._space_id = space_id
        self._title = require_text(title, "Tiêu đề", 160)
        self._detail = require_text(detail, "Nội dung", 2000, multiline=True)
        self._end = end_date
        self._revision += 1

    def moderate(self, new_status: PromoStatus | str, reply: str, as_of: str) -> None:
        if self._status != PromoStatus.PENDING:
            raise StateTransitionException("Ưu đãi đã được xử lý.")
        target = PromoStatus(new_status)
        if target not in (PromoStatus.PENDING, PromoStatus.APPROVED, PromoStatus.REJECTED):
            raise ValidationException("Kết quả kiểm duyệt không hợp lệ.")
        if target == PromoStatus.APPROVED and self._end < as_of:
            raise ValidationException("Ưu đãi đã hết hạn.")
        if target == PromoStatus.REJECTED and not (reply or "").strip():
            raise ValidationException("Nhập lý do từ chối.")
        self._status = target
        self._reply = (reply or "").strip()

    def withdraw(self, reason: str) -> None:
        if self._status != PromoStatus.PENDING:
            raise StateTransitionException("Chỉ rút ưu đãi khi chưa duyệt.")
        self._status = PromoStatus.WITHDRAWN
        self._reply = require_text(reason, "Lý do rút", 500)

    def revoke(self, reason: str) -> None:
        if self._status != PromoStatus.APPROVED:
            raise StateTransitionException("Chỉ ngừng ưu đãi đang công khai.")
        self._status = PromoStatus.STOPPED
        self._reply = require_text(reason, "Lý do ngừng", 500)


class MallEvent:
    """Public mall event with capacity control."""

    def __init__(
        self,
        event_id: str,
        title: str,
        event_date: str,
        place: str,
        detail: str,
        capacity: int,
        status: EventStatus | str = EventStatus.DRAFT,
        cancel_reason: str = "",
    ) -> None:
        if capacity <= 0:
            raise ValidationException("Sức chứa phải là số nguyên dương.")
        self._id = event_id
        self._title = require_text(title, "Tên sự kiện", 160)
        self._date = require_date(event_date, "Ngày diễn ra")
        self._place = require_text(place, "Địa điểm", 160)
        self._detail = require_text(detail, "Nội dung", 2000, multiline=True)
        self._capacity = int(capacity)
        self._status = EventStatus(status)
        self._cancel_reason = cancel_reason or ""

    @property
    def id(self) -> str:
        return self._id

    @property
    def title(self) -> str:
        return self._title

    @property
    def date(self) -> str:
        return self._date

    @property
    def place(self) -> str:
        return self._place

    @property
    def detail(self) -> str:
        return self._detail

    @property
    def capacity(self) -> int:
        return self._capacity

    @property
    def status(self) -> EventStatus:
        return self._status

    @property
    def cancel_reason(self) -> str:
        return self._cancel_reason

    def update_draft(self, title: str, event_date: str, place: str, detail: str, capacity: int, status: EventStatus | str, as_of: str) -> None:
        if self._status != EventStatus.DRAFT:
            raise StateTransitionException("Chỉ sửa sự kiện Nháp.")
        target = EventStatus(status)
        if target not in (EventStatus.DRAFT, EventStatus.PUBLIC):
            raise ValidationException("Trạng thái sự kiện không hợp lệ.")
        require_date(event_date, "Ngày sự kiện")
        if target == EventStatus.PUBLIC and event_date < as_of:
            raise ValidationException("Không thể công khai sự kiện đã qua ngày diễn ra.")
        if capacity <= 0:
            raise ValidationException("Sức chứa phải lớn hơn 0.")
        self._title = require_text(title, "Tên sự kiện", 160)
        self._date = event_date
        self._place = require_text(place, "Địa điểm", 160)
        self._detail = require_text(detail, "Nội dung", 2000, multiline=True)
        self._capacity = int(capacity)
        self._status = target

    def cancel(self, reason: str) -> None:
        if self._status != EventStatus.PUBLIC:
            raise StateTransitionException("Chỉ hủy sự kiện đang công khai.")
        self._status = EventStatus.CANCELLED
        self._cancel_reason = require_text(reason, "Lý do hủy sự kiện", 500)


class EventRegistration:
    """[Association Class n-n] Event <-> Visitor registration."""

    def __init__(self, reg_id: str, event_id: str, name: str, email: str) -> None:
        self._id = reg_id
        self._event = event_id
        self._name = require_text(name, "Họ tên", 100)
        self._email = require_email(email)

    @property
    def id(self) -> str:
        return self._id

    @property
    def event(self) -> str:
        return self._event

    @property
    def name(self) -> str:
        return self._name

    @property
    def email(self) -> str:
        return self._email


class VisitorFeedback:
    """Customer feedback / complaint processed by CSKH."""

    def __init__(
        self,
        feedback_id: str,
        name: str,
        email: str,
        feedback_type: str,
        space_id: str,
        rating: int,
        detail: str,
        status: FeedbackStatus | str = FeedbackStatus.NEW,
        reply: str = "",
        history: list[dict] | None = None,
    ) -> None:
        if feedback_type not in VALID_FEEDBACK_TYPES:
            raise ValidationException("Chủ đề phản hồi không hợp lệ.")
        if not (1 <= int(rating) <= 5):
            raise ValidationException("Điểm hài lòng phải từ 1 đến 5.")
        self._id = feedback_id
        self._name = require_text(name, "Họ tên", 100)
        self._email = require_email(email)
        self._type = feedback_type
        self._space = space_id
        self._rating = int(rating)
        self._detail = require_text(detail, "Nội dung", 2000, multiline=True)
        self._status = FeedbackStatus(status)
        self._reply = reply or ""
        self._history: list[dict] = list(history or [])

    @property
    def id(self) -> str:
        return self._id

    @property
    def name(self) -> str:
        return self._name

    @property
    def email(self) -> str:
        return self._email

    @property
    def type(self) -> str:
        return self._type

    @property
    def space(self) -> str:
        return self._space

    @property
    def rating(self) -> int:
        return self._rating

    @property
    def detail(self) -> str:
        return self._detail

    @property
    def status(self) -> FeedbackStatus:
        return self._status

    @property
    def reply(self) -> str:
        return self._reply

    @property
    def history(self) -> tuple[dict, ...]:
        return tuple(self._history)

    def respond(self, new_status: FeedbackStatus | str, reply: str, actor_label: str, at_iso: str) -> None:
        target = FeedbackStatus(new_status)
        allowed_map = {
            FeedbackStatus.NEW: (FeedbackStatus.NEW, FeedbackStatus.PROCESSING, FeedbackStatus.RESOLVED),
            FeedbackStatus.PROCESSING: (FeedbackStatus.PROCESSING, FeedbackStatus.RESOLVED),
            FeedbackStatus.RESOLVED: (FeedbackStatus.RESOLVED,),
        }
        if target not in allowed_map[self._status]:
            raise StateTransitionException("Không được chuyển ngược trạng thái phản ánh.")
        clean_reply = require_text(reply, "Phản hồi", 2000, optional=(target != FeedbackStatus.RESOLVED), multiline=True)
        if target == FeedbackStatus.RESOLVED and not clean_reply:
            raise ValidationException("Hãy nhập nội dung trả lời trước khi đóng phản ánh.")
        if self._status != target or self._reply != clean_reply:
            self._history.append({"at": at_iso, "actor": actor_label, "status": target.value, "reply": clean_reply})
        self._status = target
        self._reply = clean_reply


class MallNotice:
    """Mall-wide or tenant-targeted announcement with non-destructive withdrawal."""

    def __init__(
        self,
        notice_id: str,
        title: str,
        detail: str,
        target: str,
        notice_date: str,
        withdrawn: bool = False,
        reason: str = "",
    ) -> None:
        self._id = notice_id
        self._title = require_text(title, "Tiêu đề thông báo", 160)
        self._detail = require_text(detail, "Nội dung thông báo", 2000, multiline=True)
        self._target = target
        self._date = require_date(notice_date, "Ngày thông báo")
        self._withdrawn = bool(withdrawn)
        self._reason = reason or ""

    @property
    def id(self) -> str:
        return self._id

    @property
    def title(self) -> str:
        return self._title

    @property
    def detail(self) -> str:
        return self._detail

    @property
    def target(self) -> str:
        return self._target

    @property
    def date(self) -> str:
        return self._date

    @property
    def withdrawn(self) -> bool:
        return self._withdrawn

    @property
    def reason(self) -> str:
        return self._reason

    def withdraw(self, reason: str) -> None:
        if self._withdrawn:
            raise ConflictException("Thông báo đã được thu hồi trước đó.")
        self._withdrawn = True
        self._reason = require_text(reason, "Lý do thu hồi", 500)


class InboxNotification:
    """Persistent recipient inbox record."""

    def __init__(
        self,
        recipient: str,
        key: str,
        title: str,
        detail: str,
        dest: str,
        tag: str,
        ref: str = "",
        actor: str = "",
        read: bool = False,
        at: str = "",
    ) -> None:
        self.recipient = recipient
        self.key = key
        self.title = title
        self.detail = detail
        self.dest = dest
        self.tag = tag
        self.ref = ref
        self.actor = actor
        self.read = bool(read)
        self.at = at


class AuditLogEntry:
    """Immutable audit trail entry."""

    def __init__(self, date_display: str, role: str, msg: str) -> None:
        self.date = date_display
        self.role = role
        self.msg = msg
