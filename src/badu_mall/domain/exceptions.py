"""Custom exception hierarchy for BaDu Mall domain and application layers."""


class BaduException(Exception):
    """Base exception for all controlled system errors."""

    http_status: int = 400

    def __init__(self, message: str, field: str | None = None, code: str = "BADU_ERROR") -> None:
        super().__init__(message)
        self.message = message
        self.field = field
        self.code = code


class DomainException(BaduException):
    """Raised when a domain invariant or business rule is violated."""

    def __init__(self, message: str, field: str | None = None, code: str = "DOMAIN_ERROR") -> None:
        super().__init__(message, field=field, code=code)


class ValidationException(DomainException):
    """Raised when input format, range, or required fields fail validation."""

    def __init__(self, message: str, field: str | None = None) -> None:
        super().__init__(message, field=field, code="VALIDATION_ERROR")


class StateTransitionException(DomainException):
    """Raised when an entity attempts an illegal lifecycle state transition."""

    def __init__(self, message: str) -> None:
        super().__init__(message, code="STATE_TRANSITION_ERROR")


class ConflictException(DomainException):
    """Raised on duplicate keys, overlapping leases, or concurrency conflicts."""

    http_status: int = 409

    def __init__(self, message: str, field: str | None = None) -> None:
        super().__init__(message, field=field, code="CONFLICT_ERROR")


class NotFoundException(BaduException):
    """Raised when a requested entity does not exist."""

    http_status: int = 404

    def __init__(self, message: str) -> None:
        super().__init__(message, code="NOT_FOUND")


class UnauthorizedRoleException(BaduException):
    """Raised when the authenticated actor lacks required RBAC permissions."""

    http_status: int = 403

    def __init__(self, message: str = "Vai trò hiện tại không có quyền thực hiện.") -> None:
        super().__init__(message, code="UNAUTHORIZED_ROLE")


class DataAccessException(BaduException):
    """Raised when persistence or database transaction execution fails."""

    http_status: int = 500

    def __init__(self, message: str) -> None:
        super().__init__(message, code="DATA_ACCESS_ERROR")
