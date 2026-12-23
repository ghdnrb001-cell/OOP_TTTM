"""[Module TV1] Leasing, Spatial Map & Tenant Domain Entities with strict invariants."""
from __future__ import annotations

import re
from abc import ABC, abstractmethod
from datetime import date

from .date_utils import (
    days_between_inclusive,
    month_end,
    months_between,
    require_date,
    require_date_range,
    require_email,
    require_text,
)
from .enums import LeaseStatus, RequestStatus, SpaceKind
from .exceptions import ConflictException, StateTransitionException, ValidationException

_SPACE_CODE_RE = re.compile(r"^[A-Z0-9-]+$")
_TAX_CODE_RE = re.compile(r"^\d{10,13}$")


class Space:
    """Commercial unit inside BaDu Mall (linked 1-1 with a MapUnit)."""

    def __init__(
        self,
        space_id: str,
        floor: int,
        zone: str,
        kind: SpaceKind | str,
        area: float,
        rate: int,
        off: bool = False,
        map_key: str = "",
    ) -> None:
        code = (space_id or "").strip().upper()
        if not _SPACE_CODE_RE.match(code):
            raise ValidationException("Mã gian chỉ gồm chữ in hoa, số và dấu '-'.", "code")
        if not (1 <= int(floor) <= 5):
            raise ValidationException("Tầng phải từ 1 đến 5.", "floor")
        if zone not in ("A", "B", "C"):
            raise ValidationException("Khu vực phải là A, B hoặc C.", "zone")
        if area <= 0:
            raise ValidationException("Diện tích phải lớn hơn 0.", "area")
        if rate < 0:
            raise ValidationException("Đơn giá không được âm.", "rate")
        self._id = code
        self._floor = int(floor)
        self._zone = zone
        self._kind = SpaceKind(kind)
        self._area = float(area)
        self._rate = int(rate)
        self._off = bool(off)
        self._map_key = map_key

    @property
    def id(self) -> str:
        return self._id

    @property
    def floor(self) -> int:
        return self._floor

    @property
    def zone(self) -> str:
        return self._zone

    @property
    def kind(self) -> SpaceKind:
        return self._kind

    @property
    def area(self) -> float:
        return self._area

    @property
    def rate(self) -> int:
        return self._rate

    @property
    def off(self) -> bool:
        return self._off

    @property
    def map_key(self) -> str:
        return self._map_key

    def update_details(
        self,
        kind: SpaceKind | str,
        area: float,
        rate: int,
        off: bool,
        has_lease_history: bool,
        has_binding_records: bool,
    ) -> None:
        if area <= 0 or rate <= 0:
            raise ValidationException("Diện tích và đơn giá phải lớn hơn 0.")
        if has_lease_history and float(area) != self._area:
            raise ConflictException("Gian đã có lịch sử hợp đồng: không được đổi diện tích.")
        if off and not self._off and has_binding_records:
            raise ConflictException("Gian có hợp đồng hoặc hồ sơ thuê chưa xử lý; không thể ngừng khai thác.")
        self._kind = SpaceKind(kind)
        self._area = float(area)
        self._rate = int(rate)
        self._off = bool(off)

    def set_off(self, off: bool, has_binding_records: bool) -> None:
        if off == self._off:
            raise ConflictException("Trạng thái khai thác không thay đổi.")
        if off and has_binding_records:
            raise ConflictException("Gian đang có hợp đồng hoặc đăng ký thuê chưa xử lý.")
        self._off = bool(off)


class MapUnit:
    """Spatial slot on the 5-floor interactive SVG mall map."""

    def __init__(
        self,
        key: str,
        floor: int,
        zone: str,
        kind: str,
        x: float,
        y: float,
        w: float,
        h: float,
        label: str = "",
        space_id: str | None = None,
    ) -> None:
        if not (1 <= int(floor) <= 5):
            raise ValidationException("Tầng sơ đồ phải từ 1 đến 5.")
        if w <= 0 or h <= 0 or x < 0 or y < 0 or x + w > 1500 or y + h > 900:
            raise ValidationException("Tọa độ hình học sơ đồ không hợp lệ.")
        self._key = key
        self._floor = int(floor)
        self._zone = zone
        self._kind = kind
        self._x = float(x)
        self._y = float(y)
        self._w = float(w)
        self._h = float(h)
        self._label = label or ""
        self._space_id = space_id or None

    @property
    def key(self) -> str:
        return self._key

    @property
    def floor(self) -> int:
        return self._floor

    @property
    def zone(self) -> str:
        return self._zone

    @property
    def kind(self) -> str:
        return self._kind

    @property
    def x(self) -> float:
        return self._x

    @property
    def y(self) -> float:
        return self._y

    @property
    def w(self) -> float:
        return self._w

    @property
    def h(self) -> float:
        return self._h

    @property
    def label(self) -> str:
        return self._label

    @property
    def space_id(self) -> str | None:
        return self._space_id

    def bind_space(self, space: Space, label: str = "", allow_initial: bool = False) -> None:
        if not allow_initial and self._space_id is None and self._kind != "reserve":
            raise ConflictException("Vị trí này không phải ô dự phòng.")
        if self._h < 55 and space.kind != SpaceKind.KIOSK:
            raise ValidationException("Ô kiosk chỉ được tạo loại kiosk.")
        self._space_id = space.id
        self._kind = space.kind.value
        self._label = label

    def release_to_reserve(self) -> None:
        self._space_id = None
        self._kind = "reserve"
        self._label = "Kiosk dự phòng" if self._h < 55 else "Ô dự phòng"


class Tenant:
    """Tenant partner entity separating legal profile from operational contacts."""

    def __init__(
        self,
        tenant_id: str,
        name: str,
        tax: str,
        industry: str,
        email: str,
        registered_name: str = "",
        address: str = "",
        rep_name: str = "",
        rep_title: str = "",
        rep_phone: str = "",
        rep_email: str = "",
        contact_name: str = "",
        contact_title: str = "",
        phone: str = "",
        contact_address: str = "",
        emergency_phone: str = "",
        inactive: bool = False,
    ) -> None:
        self._id = require_text(tenant_id, "Mã khách thuê", 64)
        self._name = require_text(name, "Tên doanh nghiệp", 100, field="name")
        tax_clean = (tax or "").strip()
        if not _TAX_CODE_RE.match(tax_clean):
            raise ValidationException("Mã số thuế phải có 10–13 chữ số.", field="tax")
        self._tax = tax_clean
        self._industry = require_text(industry, "Ngành hàng", 100, field="industry")
        self._email = require_email(email, field="email")
        self._registered_name = require_text(registered_name, "Tên pháp lý", 150, optional=True)
        self._address = require_text(address, "Địa chỉ đăng ký", 250, optional=True)
        self._rep_name = require_text(rep_name, "Người đại diện", 100, optional=True)
        self._rep_title = require_text(rep_title, "Chức vụ người đại diện", 100, optional=True)
        self._rep_phone = self._validate_optional_phone(rep_phone, "Điện thoại người đại diện")
        self._rep_email = require_email(rep_email) if (rep_email or "").strip() else ""
        self._contact_name = require_text(contact_name, "Người liên hệ", 100, optional=True)
        self._contact_title = require_text(contact_title, "Chức vụ người liên hệ", 100, optional=True)
        self._phone = self._validate_optional_phone(phone, "Số điện thoại liên hệ")
        self._contact_address = require_text(contact_address, "Địa chỉ liên hệ", 250, optional=True)
        self._emergency_phone = self._validate_optional_phone(emergency_phone, "Số điện thoại khẩn cấp")
        self._inactive = bool(inactive)

    @staticmethod
    def _validate_optional_phone(raw: str, label: str, field: str | None = None) -> str:
        v = require_text(raw, label, 25, optional=True, field=field)
        if not v:
            return ""
        digits = re.sub(r"\D", "", v)
        if not re.match(r"^\+?[0-9 ()-]+$", v) or not (9 <= len(digits) <= 15):
            raise ValidationException(f"{label} phải có từ 9 đến 15 chữ số.", field=field)
        return v

    @property
    def id(self) -> str:
        return self._id

    @property
    def name(self) -> str:
        return self._name

    @property
    def tax(self) -> str:
        return self._tax

    @property
    def industry(self) -> str:
        return self._industry

    @property
    def email(self) -> str:
        return self._email

    @property
    def registered_name(self) -> str:
        return self._registered_name

    @property
    def address(self) -> str:
        return self._address

    @property
    def rep_name(self) -> str:
        return self._rep_name

    @property
    def rep_title(self) -> str:
        return self._rep_title

    @property
    def rep_phone(self) -> str:
        return self._rep_phone

    @property
    def rep_email(self) -> str:
        return self._rep_email

    @property
    def contact_name(self) -> str:
        return self._contact_name

    @property
    def contact_title(self) -> str:
        return self._contact_title

    @property
    def phone(self) -> str:
        return self._phone

    @property
    def contact_address(self) -> str:
        return self._contact_address

    @property
    def emergency_phone(self) -> str:
        return self._emergency_phone

    @property
    def inactive(self) -> bool:
        return self._inactive

    def update_operational_contact(
        self,
        contact_name: str,
        contact_title: str,
        phone: str,
        email: str,
        contact_address: str,
        emergency_phone: str,
    ) -> None:
        self._contact_name = require_text(contact_name, "Họ tên người liên hệ", 100, field="b95pcontactName")
        self._contact_title = require_text(contact_title, "Chức vụ / vai trò", 100, optional=True)
        cleaned_phone = self._validate_optional_phone(phone, "Số điện thoại liên hệ", field="b95pphone")
        if not cleaned_phone:
            raise ValidationException("Vui lòng nhập số điện thoại liên hệ.", field="b95pphone")
        self._phone = cleaned_phone
        self._email = require_email(email, field="b95pemail")
        self._contact_address = require_text(contact_address, "Địa chỉ liên hệ", 250, optional=True)
        self._emergency_phone = self._validate_optional_phone(emergency_phone, "Số điện thoại khẩn cấp")

    def set_inactive(self, inactive: bool, has_open_obligations: bool) -> None:
        if inactive and has_open_obligations:
            raise ConflictException("Khách còn hợp đồng, công nợ hoặc yêu cầu đang mở.")
        self._inactive = bool(inactive)


class LeaseItem:
    """[Association Class n-n] Lease <-> Space with historical rent & area snapshot."""

    def __init__(self, space_id: str, area: float, rent: int) -> None:
        if area <= 0:
            raise ValidationException("Diện tích thuê phải lớn hơn 0.")
        if not isinstance(rent, int) or rent <= 0:
            raise ValidationException("Tiền thuê/tháng phải là số nguyên dương.")
        self._space = space_id
        self._area = float(area)
        self._rent = int(rent)

    @property
    def space(self) -> str:
        return self._space

    @property
    def area(self) -> float:
        return self._area

    @property
    def rent(self) -> int:
        return self._rent


class Lease:
    """Lease aggregate root enforcing lifecycle, deposit, and multi-space invariants."""

    APPROVAL_THRESHOLD_VND = 500_000_000
    DEPOSIT_MONTHS = 3

    @classmethod
    def configure_business_rules(cls, approval_threshold_vnd: int, deposit_months: int) -> None:
        """Apply external business thresholds loaded from config/appsettings.json."""
        if approval_threshold_vnd <= 0 or deposit_months <= 0:
            raise ValidationException("Tham số ngưỡng duyệt và số tháng cọc phải lớn hơn 0.")
        cls.APPROVAL_THRESHOLD_VND = int(approval_threshold_vnd)
        cls.DEPOSIT_MONTHS = int(deposit_months)

    def __init__(
        self,
        lease_id: str,
        tenant_id: str,
        start: str,
        end: str,
        items: list[LeaseItem],
        status: LeaseStatus | str = LeaseStatus.DRAFT,
        policy: str = "standard",
        deposit: int = 0,
        deposit_refunded: int = 0,
        deposit_received_at: str = "",
        received: str = "",
        returned: str = "",
        closed_at: str = "",
        approval_reply: str = "",
        cancel_reason: str = "",
        revision: int = 0,
    ) -> None:
        require_date_range(start, end)
        if not items:
            raise ValidationException("Hợp đồng phải có ít nhất một gian hàng.")
        space_ids = [it.space for it in items]
        if len(set(space_ids)) != len(space_ids):
            raise ValidationException("Không được chọn trùng gian trong hợp đồng.")
        if deposit < 0 or deposit_refunded < 0:
            raise ValidationException("Tiền cọc không được âm.")
        self._id = lease_id
        self._tenant = tenant_id
        self._start = start
        self._end = end
        self._items: list[LeaseItem] = list(items)
        self._status = LeaseStatus(status)
        self._policy = policy or "standard"
        self._deposit = int(deposit)
        self._deposit_refunded = int(deposit_refunded)
        self._deposit_received_at = deposit_received_at or ""
        self._received = received or ""
        self._returned = returned or ""
        self._closed_at = closed_at or ""
        self._approval_reply = approval_reply or ""
        self._cancel_reason = cancel_reason or ""
        self._revision = int(revision)

    @property
    def id(self) -> str:
        return self._id

    @property
    def tenant(self) -> str:
        return self._tenant

    @property
    def start(self) -> str:
        return self._start

    @property
    def end(self) -> str:
        return self._end

    @property
    def items(self) -> tuple[LeaseItem, ...]:
        """Read-only tuple protecting internal list invariant (IReadOnlyList)."""
        return tuple(self._items)

    @property
    def status(self) -> LeaseStatus:
        return self._status

    @property
    def policy(self) -> str:
        return self._policy

    @property
    def deposit(self) -> int:
        return self._deposit

    @property
    def deposit_refunded(self) -> int:
        return self._deposit_refunded

    @property
    def deposit_received_at(self) -> str:
        return self._deposit_received_at

    @property
    def received(self) -> str:
        return self._received

    @property
    def returned(self) -> str:
        return self._returned

    @property
    def closed_at(self) -> str:
        return self._closed_at

    @property
    def approval_reply(self) -> str:
        return self._approval_reply

    @property
    def cancel_reason(self) -> str:
        return self._cancel_reason

    @property
    def revision(self) -> int:
        return self._revision

    def monthly_rent(self) -> int:
        return sum(it.rent for it in self._items)

    def required_deposit(self) -> int:
        return self.monthly_rent() * self.DEPOSIT_MONTHS

    def prorated_rent_for_month(self, item: LeaseItem, month: str, from_bound: str | None = None, to_bound: str | None = None) -> tuple[int, int, str, str]:
        a = from_bound or self._received or self._start
        b = to_bound or self._returned or self._end
        lo = max(f"{month}-01", a)
        m_end = month_end(month)
        hi = min(m_end, b)
        if lo > hi:
            return 0, 0, lo, hi
        days = days_between_inclusive(lo, hi)
        days_in_month = int(m_end[-2:])
        amount = round(item.rent * days / days_in_month)
        return amount, days, lo, hi

    def total_contract_value(self) -> int:
        total = 0
        for m in months_between(self._start, self._end):
            for it in self._items:
                amt, _, _, _ = self.prorated_rent_for_month(it, m, self._start, self._end)
                total += amt
        return total

    def needs_director_approval(self) -> bool:
        return self.total_contract_value() > self.APPROVAL_THRESHOLD_VND

    def update_draft(self, tenant_id: str, start: str, end: str, items: list[LeaseItem], policy: str) -> None:
        if self._status != LeaseStatus.DRAFT:
            raise StateTransitionException("Chỉ bản nháp mới được chỉnh sửa.")
        require_date_range(start, end)
        if not items or len({it.space for it in items}) != len(items):
            raise ValidationException("Danh sách gian hàng không hợp lệ hoặc bị trùng.")
        self._tenant = tenant_id
        self._start = start
        self._end = end
        self._items = list(items)
        self._policy = policy
        self._revision += 1

    def transition_to(self, new_status: LeaseStatus) -> None:
        self._status = new_status

    def return_to_draft(self, reason: str) -> None:
        if self._status != LeaseStatus.PENDING_APPROVAL:
            raise StateTransitionException("Chỉ hợp đồng đang chờ duyệt mới được trả về sửa.")
        self._status = LeaseStatus.DRAFT
        self._approval_reply = require_text(reason, "Nội dung cần chỉnh sửa", 500)
        self._revision += 1

    def cancel(self, reason: str) -> None:
        if self._status not in (LeaseStatus.DRAFT, LeaseStatus.PENDING_APPROVAL, LeaseStatus.APPROVED, LeaseStatus.SIGNED):
            raise StateTransitionException("Đã bàn giao; phải quyết toán theo quy trình thanh lý.")
        if self._deposit > 0:
            raise ConflictException("Hợp đồng đã thu cọc; không thể hủy trực tiếp.")
        self._status = LeaseStatus.CANCELLED
        self._cancel_reason = require_text(reason, "Lý do hủy", 500)

    def collect_deposit(self, amount: int, received_at: str) -> None:
        if self._status != LeaseStatus.SIGNED:
            raise StateTransitionException("Chỉ thu cọc cho hợp đồng đã ký.")
        remaining = self.required_deposit() - self._deposit
        if amount <= 0 or amount > remaining:
            raise ValidationException("Số tiền cọc thu không hợp lệ hoặc vượt mức yêu cầu.")
        self._deposit += int(amount)
        self._deposit_received_at = require_date(received_at, "Ngày thu cọc")

    def handover_open(self, handover_date: str) -> None:
        if self._status != LeaseStatus.SIGNED:
            raise StateTransitionException("Hợp đồng chưa ở trạng thái Đã ký.")
        if self._deposit < self.required_deposit():
            raise ConflictException("Chưa thu đủ tiền cọc trước khi bàn giao.")
        require_date(handover_date, "Ngày bàn giao")
        if not (self._start <= handover_date <= self._end):
            raise ValidationException("Ngày bàn giao phải nằm trong kỳ hợp đồng.")
        self._received = handover_date
        self._status = LeaseStatus.ACTIVE

    def handover_close(self, return_date: str) -> None:
        if self._status != LeaseStatus.ACTIVE:
            raise StateTransitionException("Chỉ trả mặt bằng cho hợp đồng đang thuê.")
        require_date(return_date, "Ngày trả mặt bằng")
        if not (self._start <= return_date <= self._end):
            raise ValidationException("Ngày trả mặt bằng phải nằm trong kỳ hợp đồng.")
        self._returned = return_date
        self._status = LeaseStatus.CLOSING

    def settle_and_close(self, closed_at: str) -> int:
        if self._status != LeaseStatus.CLOSING:
            raise StateTransitionException("Hợp đồng chưa ở trạng thái Chờ thanh lý.")
        refund = self._deposit
        self._deposit_refunded = refund
        self._deposit = 0
        self._status = LeaseStatus.CLOSED
        self._closed_at = require_date(closed_at, "Ngày đóng hợp đồng")
        return refund


class CommercialSubmission(ABC):
    """[Inheritance + LSP Base] Abstract commercial intake request from visitors or tenants."""

    def __init__(self, req_id: str, detail: str, status: str, reply: str = "") -> None:
        self._id = req_id
        self._detail = require_text(detail, "Nội dung", 2000, optional=True, multiline=True)
        self._status = status
        self._reply = reply or ""

    @property
    def id(self) -> str:
        return self._id

    @property
    def detail(self) -> str:
        return self._detail

    @property
    def status(self) -> str:
        return self._status

    @property
    def reply(self) -> str:
        return self._reply

    @abstractmethod
    def can_withdraw(self) -> bool:
        """LSP contract: returns True iff requester may still withdraw this submission."""

    @abstractmethod
    def withdraw(self, reason: str) -> None:
        """LSP contract: withdraws an unprocessed submission preserving audit history."""


class LeaseRequest(CommercialSubmission):
    """Public visitor application to lease a vacant space."""

    def __init__(
        self,
        request_id: str,
        space_id: str,
        brand_name: str,
        industry: str,
        contact_name: str,
        email: str,
        phone: str,
        expected_date: str,
        detail: str = "",
        status: RequestStatus | str = RequestStatus.PENDING,
        reply: str = "",
        lease_id: str | None = None,
    ) -> None:
        super().__init__(request_id, detail, RequestStatus(status).value, reply)
        self._space = space_id
        self._name = require_text(brand_name, "Thương hiệu", 100)
        self._industry = require_text(industry, "Ngành hàng", 100)
        self._contact = require_text(contact_name, "Người liên hệ", 100)
        self._email = require_email(email)
        digits = re.sub(r"\D", "", phone or "")
        if not re.match(r"^\+?[\d ()-]+$", phone or "") or not (8 <= len(digits) <= 15):
            raise ValidationException("Số điện thoại cần 8–15 chữ số.")
        self._phone = phone.strip()
        self._date = require_date(expected_date, "Ngày dự kiến")
        self._lease_id = lease_id or None

    @property
    def space(self) -> str:
        return self._space

    @property
    def name(self) -> str:
        return self._name

    @property
    def industry(self) -> str:
        return self._industry

    @property
    def contact(self) -> str:
        return self._contact

    @property
    def email(self) -> str:
        return self._email

    @property
    def phone(self) -> str:
        return self._phone

    @property
    def date(self) -> str:
        return self._date

    @property
    def lease_id(self) -> str | None:
        return self._lease_id

    def can_withdraw(self) -> bool:
        return self._status == RequestStatus.PENDING.value and self._lease_id is None

    def withdraw(self, reason: str) -> None:
        if not self.can_withdraw():
            raise StateTransitionException("Hồ sơ đã được xử lý, không thể rút.")
        self._status = RequestStatus.WITHDRAWN.value
        self._reply = require_text(reason, "Lý do rút", 500)

    def decide(self, decision: str, reply: str) -> None:
        if self._lease_id or self._status not in (RequestStatus.PENDING.value, RequestStatus.APPROVED.value):
            raise StateTransitionException("Hồ sơ đã chuyển hợp đồng hoặc đã đóng.")
        if decision not in (RequestStatus.PENDING.value, RequestStatus.APPROVED.value, RequestStatus.REJECTED.value):
            raise ValidationException("Quyết định không hợp lệ.")
        if decision == RequestStatus.REJECTED.value and not (reply or "").strip():
            raise ValidationException("Nhập lý do từ chối.")
        self._status = decision
        self._reply = (reply or "").strip()

    def link_lease(self, lease_id: str) -> None:
        if self._status != RequestStatus.APPROVED.value or self._lease_id is not None:
            raise StateTransitionException("Hồ sơ chưa duyệt hoặc đã lập hợp đồng.")
        self._lease_id = lease_id

    def unlink_lease(self, lease_id: str) -> None:
        if self._lease_id != lease_id:
            raise StateTransitionException("Hồ sơ không liên kết với hợp đồng cần gỡ.")
        self._lease_id = None


class RenewalRequest(CommercialSubmission):
    """Tenant request to renew an active lease or return space early."""

    def __init__(
        self,
        renewal_id: str,
        lease_id: str,
        tenant_id: str,
        req_type: str,
        target_date: str,
        detail: str,
        status: str = "Mới",
        reply: str = "",
    ) -> None:
        if req_type not in ("Gia hạn", "Trả mặt bằng"):
            raise ValidationException("Loại yêu cầu hợp đồng không hợp lệ.")
        if status not in ("Mới", "Đã tiếp nhận", "Từ chối", "Đã rút"):
            raise ValidationException("Trạng thái yêu cầu hợp đồng không hợp lệ.")
        super().__init__(renewal_id, require_text(detail, "Nội dung", 2000, multiline=True), status, reply)
        self._lease = lease_id
        self._tenant = tenant_id
        self._type = req_type
        self._date = require_date(target_date, "Ngày mong muốn")

    @property
    def lease(self) -> str:
        return self._lease

    @property
    def tenant(self) -> str:
        return self._tenant

    @property
    def type(self) -> str:
        return self._type

    @property
    def date(self) -> str:
        return self._date

    def can_withdraw(self) -> bool:
        return self._status == "Mới"

    def withdraw(self, reason: str) -> None:
        if not self.can_withdraw():
            raise StateTransitionException("Yêu cầu đã được xử lý, không thể rút.")
        self._status = "Đã rút"
        self._reply = require_text(reason, "Lý do rút", 500)

    def process(self, status: str, reply: str) -> None:
        if self._status != "Mới":
            raise StateTransitionException("Yêu cầu đã được xử lý.")
        if status not in ("Đã tiếp nhận", "Từ chối"):
            raise ValidationException("Kết quả xử lý không hợp lệ.")
        self._status = status
        self._reply = require_text(reply, "Phản hồi", 2000, multiline=True)
