"""Domain enumerations (>2 values each) matching 3NF database CHECK constraints."""
from enum import Enum


class SpaceKind(str, Enum):
    RETAIL = "retail"
    FOOD = "food"
    ANCHOR = "anchor"
    KIOSK = "kiosk"


class LeaseStatus(str, Enum):
    DRAFT = "Draft"
    PENDING_APPROVAL = "PendingApproval"
    APPROVED = "Approved"
    SIGNED = "Signed"
    ACTIVE = "Active"
    CLOSING = "Closing"
    CLOSED = "Closed"
    CANCELLED = "Cancelled"


class MeterReadingKind(str, Enum):
    OPEN = "OPEN"
    PERIOD = "PERIOD"
    CLOSE = "CLOSE"


class InvoiceStatus(str, Enum):
    ISSUED = "Issued"
    PARTIAL_PAID = "PartialPaid"
    PAID = "Paid"
    CANCELLED = "Cancelled"


class TicketStatus(str, Enum):
    NEW = "Mới"
    RECEIVED = "Đã tiếp nhận"
    ASSIGNED = "Đã phân công"
    IN_PROGRESS = "Đang xử lý"
    PENDING_INSPECTION = "Chờ nghiệm thu"
    PENDING_HANDOVER = "Chờ bàn giao"
    COMPLETED = "Hoàn thành"
    CANCELLED = "Đã hủy"


class TicketPriority(str, Enum):
    NORMAL = "Bình thường"
    HIGH = "Cao"
    URGENT = "Khẩn"


class RequestStatus(str, Enum):
    PENDING = "Chờ duyệt"
    APPROVED = "Đã duyệt"
    REJECTED = "Từ chối"
    WITHDRAWN = "Đã rút"


class PromoStatus(str, Enum):
    PENDING = "Chờ duyệt"
    APPROVED = "Đã duyệt"
    REJECTED = "Từ chối"
    WITHDRAWN = "Đã rút"
    STOPPED = "Đã ngừng"


class EventStatus(str, Enum):
    DRAFT = "Nháp"
    PUBLIC = "Công khai"
    CANCELLED = "Đã hủy"


class FeedbackStatus(str, Enum):
    NEW = "Mới"
    PROCESSING = "Đang xử lý"
    RESOLVED = "Đã xử lý"


class UserRole(str, Enum):
    ADMIN = "admin"
    MANAGER = "manager"
    LEASE = "lease"
    BILL = "bill"
    CSKH = "cskh"
    FM_COORD = "fmcoord"
    TECH = "tech"
    SUPERVISOR = "supervisor"
    MARKETING = "marketing"
    TENANT = "tenant"
