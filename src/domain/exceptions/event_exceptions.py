"""Event-related domain exceptions."""

from .base import DomainException


class EventValidationError(DomainException):
    """Ошибка валидации мероприятия."""
    pass


class InvalidEventFieldError(DomainException):
    """Ошибка при обновлении несуществующего поля мероприятия."""
    pass


class CalendarIntegrationError(DomainException):
    """Ошибка при создании данных для календаря."""
    pass