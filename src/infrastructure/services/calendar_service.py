"""Сервис для работы с календарными интеграциями."""

from typing import List
from ...application.interfaces.services import CalendarServiceInterface
from ...domain.entities.event import Event
from ...domain.value_objects.calendar_data import CalendarData


class CalendarService(CalendarServiceInterface):
    """Конкретная реализация сервиса календаря."""
    
    def generate_google_calendar_url(self, event: Event) -> str:
        """Генерирует URL для добавления события в Google Calendar."""
        calendar_data = self._event_to_calendar_data(event)
        return calendar_data.generate_google_calendar_url()
    
    def validate_calendar_data(self, event: Event) -> List[str]:
        """Проверяет данные события для календаря и возвращает недостающие поля."""
        calendar_data = self._event_to_calendar_data(event)
        return calendar_data.missing_fields()
    
    def _event_to_calendar_data(self, event: Event) -> CalendarData:
        """Преобразует Event в CalendarData."""
        # Формируем location из venue и address
        location = None
        if event.venue and event.address:
            location = f"{event.venue}, {event.address}"
        elif event.venue:
            location = event.venue
        elif event.address:
            location = event.address
            
        return CalendarData(
            title=event.title,
            start_datetime=event.start_datetime,
            end_datetime=event.end_datetime,
            location=location,
            description=event.description
        )