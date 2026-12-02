"""Security utilities: PBKDF2-HMAC-SHA256 password hashing, session tokens, and BLL RBAC Guard."""
from __future__ import annotations

import hashlib
import hmac
import secrets
from dataclasses import dataclass

from ..domain.enums import UserRole
from ..domain.exceptions import UnauthorizedRoleException
from ..domain.interfaces import IPasswordHasher

ROLE_ALLOWED_MODULES: dict[str, frozenset[str]] = {
    "admin": frozenset({
        "dashboard", "spaces", "map", "tenants", "applications", "renewals",
        "leases", "handover", "services", "methods", "meters", "invoices",
        "claims", "payments", "reports", "support", "marketing", "eventsAdmin",
        "reviews", "guide", "users", "backup",
    }),
    "manager": frozenset({"dashboard", "leases", "handover", "reports", "guide"}),
    "lease": frozenset({"dashboard", "spaces", "map", "tenants", "applications", "renewals", "leases", "handover", "reports", "guide"}),
    "bill": frozenset({"dashboard", "leases", "services", "methods", "invoices", "claims", "payments", "reports", "guide"}),
    "cskh": frozenset({"dashboard", "support", "reviews", "guide"}),
    "fmcoord": frozenset({"dashboard", "support", "guide"}),
    "tech": frozenset({"dashboard", "support", "meters", "reports", "guide"}),
    "supervisor": frozenset({"dashboard", "support", "guide"}),
    "marketing": frozenset({"dashboard", "marketing", "eventsAdmin", "guide"}),
}


@dataclass(frozen=True)
class ActorContext:
    """Authenticated caller identity enforced inside BLL services."""

    role: str
    username: str = "system"
    tenant_id: str | None = None
    technician_name: str = ""


class PasswordHasher(IPasswordHasher):
    """Salted PBKDF2-HMAC-SHA256 password hashing (never stores plaintext)."""

    def __init__(self, iterations: int = 120_000) -> None:
        self._iterations = iterations

    def hash_password(self, raw_password: str, salt: str | None = None) -> tuple[str, str]:
        chosen_salt = salt or secrets.token_hex(16)
        digest = hashlib.pbkdf2_hmac(
            "sha256",
            raw_password.encode("utf-8"),
            chosen_salt.encode("utf-8"),
            self._iterations,
        ).hex()
        return digest, chosen_salt

    def verify(self, raw_password: str, expected_hash: str, salt: str) -> bool:
        computed, _ = self.hash_password(raw_password, salt=salt)
        return hmac.compare_digest(computed, expected_hash)


class AuthGuard:
    """Service-layer RBAC enforcement (cannot be bypassed by calling BLL directly)."""

    @staticmethod
    def require_staff_module(actor: ActorContext, module: str) -> None:
        if actor.role == UserRole.TENANT.value:
            raise UnauthorizedRoleException("Tài khoản người thuê không được truy cập chức năng nội bộ.")
        allowed = ROLE_ALLOWED_MODULES.get(actor.role)
        if not allowed or module not in allowed:
            raise UnauthorizedRoleException(f"Vai trò '{actor.role}' không có quyền truy cập phân hệ '{module}'.")

    @staticmethod
    def require_roles(actor: ActorContext, *roles: str) -> None:
        if actor.role not in roles:
            raise UnauthorizedRoleException(f"Chỉ các vai trò {', '.join(roles)} mới được phép thực hiện thao tác này.")

    @staticmethod
    def require_tenant(actor: ActorContext, expected_tenant_id: str | None = None) -> str:
        if actor.role != UserRole.TENANT.value or not actor.tenant_id:
            raise UnauthorizedRoleException("Vui lòng đăng nhập cổng người thuê.")
        if expected_tenant_id and actor.tenant_id != expected_tenant_id:
            raise UnauthorizedRoleException("Không được truy cập dữ liệu của doanh nghiệp khác.")
        return actor.tenant_id
