"""Authentication Service verifying salted PBKDF2 password hashes."""
from __future__ import annotations

import secrets

from ..domain.enums import UserRole
from ..domain.exceptions import UnauthorizedRoleException, ValidationException
from ..domain.interfaces import IPasswordHasher, ITenantRepository, IUserRepository
from .dto import AuthSessionDTO
from .security import ActorContext


class AuthService:
    """Manages staff & tenant login and server-side session tokens."""

    def __init__(
        self,
        user_repo: IUserRepository,
        tenant_repo: ITenantRepository,
        hasher: IPasswordHasher,
    ) -> None:
        self._user_repo = user_repo
        self._tenant_repo = tenant_repo
        self._hasher = hasher
        self._sessions: dict[str, ActorContext] = {}

    def login_staff(self, username: str, password: str) -> AuthSessionDTO:
        user = self._user_repo.get_by_username((username or "").strip())
        if not user or not user.active or user.role == UserRole.TENANT:
            raise UnauthorizedRoleException("Tên đăng nhập hoặc mật khẩu nhân viên không đúng.")
        if not self._hasher.verify(password or "", user.password_hash, user.salt):
            raise UnauthorizedRoleException("Tên đăng nhập hoặc mật khẩu nhân viên không đúng.")
        return self._issue_session(
            ActorContext(
                role=user.role.value,
                username=user.username,
                technician_name=user.technician_name,
            ),
            display_name=user.display_name,
        )

    def login_tenant(self, tenant_id: str, password: str) -> AuthSessionDTO:
        tid = (tenant_id or "").strip()
        if not tid:
            raise ValidationException("Vui lòng chọn tài khoản doanh nghiệp.")
        tenant = self._tenant_repo.get_tenant(tid)
        if not tenant or tenant.inactive:
            raise UnauthorizedRoleException("Tài khoản doanh nghiệp không tồn tại hoặc đã ngừng hoạt động.")
        user = self._user_repo.get_by_tenant(tid)
        if not user or not user.active or not self._hasher.verify(password or "", user.password_hash, user.salt):
            raise UnauthorizedRoleException("Mật khẩu không đúng (mật khẩu mẫu là demo123).")
        return self._issue_session(
            ActorContext(role=UserRole.TENANT.value, username=user.username, tenant_id=tid),
            display_name=tenant.name,
        )

    def _issue_session(self, actor: ActorContext, display_name: str) -> AuthSessionDTO:
        token = secrets.token_urlsafe(24)
        self._sessions[token] = actor
        return AuthSessionDTO(
            token=token,
            role=actor.role,
            username=actor.username,
            display_name=display_name,
            tenant_id=actor.tenant_id,
            technician_name=actor.technician_name,
        )

    def resolve_token(self, token: str | None) -> ActorContext | None:
        if not token:
            return None
        return self._sessions.get(token.strip())

    def logout(self, token: str | None) -> None:
        if token:
            self._sessions.pop(token.strip(), None)
