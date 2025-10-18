"""Session-related domain exceptions."""

from .base import DomainException


class SessionExpiredError(DomainException):
    """Ошибка истекшей сессии."""
    pass


class SessionStateError(DomainException):
    """Ошибка состояния сессии."""
    pass


class InvalidSessionTransitionError(DomainException):
    """Ошибка недопустимого перехода между состояниями сессии."""
    pass