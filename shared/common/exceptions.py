"""
Custom exceptions for Altrion services.
"""
from typing import Optional


class AltrionException(Exception):
    """Base exception for Altrion services."""

    def __init__(self, message: str, status_code: int = 500, detail: Optional[dict] = None):
        self.message = message
        self.status_code = status_code
        self.detail = detail or {}
        super().__init__(self.message)


class AuthenticationError(AltrionException):
    """Authentication failed."""

    def __init__(self, message: str = "Authentication failed", detail: Optional[dict] = None):
        super().__init__(message, status_code=401, detail=detail)


class AuthorizationError(AltrionException):
    """Authorization failed."""

    def __init__(self, message: str = "Not authorized", detail: Optional[dict] = None):
        super().__init__(message, status_code=403, detail=detail)


class NotFoundError(AltrionException):
    """Resource not found."""

    def __init__(self, message: str = "Resource not found", detail: Optional[dict] = None):
        super().__init__(message, status_code=404, detail=detail)


class ValidationError(AltrionException):
    """Validation failed."""

    def __init__(self, message: str = "Validation failed", detail: Optional[dict] = None):
        super().__init__(message, status_code=422, detail=detail)


class ConflictError(AltrionException):
    """Resource conflict."""

    def __init__(self, message: str = "Resource already exists", detail: Optional[dict] = None):
        super().__init__(message, status_code=409, detail=detail)


class OAuthError(AltrionException):
    """OAuth flow error."""

    def __init__(self, message: str = "OAuth error", detail: Optional[dict] = None):
        super().__init__(message, status_code=400, detail=detail)


class ExternalServiceError(AltrionException):
    """External service error."""

    def __init__(self, message: str = "External service error", detail: Optional[dict] = None):
        super().__init__(message, status_code=502, detail=detail)
