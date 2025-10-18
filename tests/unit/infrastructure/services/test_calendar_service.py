"""Unit tests for Calendar service."""

import pytest
from datetime import datetime, timezone
from src.infrastructure.services.calendar_service import CalendarService
from src.domain.entities.event import Event, EventType


class TestCalendarService:
    """Тесты CalendarService."""
    
    def setup_method(self):
        """Подготовка к каждому тесту."""
        self.service = CalendarService()
    
    def test_generate_google_calendar_url_complete_event(self):
        """Тест генерации URL для полного события."""
        # Arrange
        event = Event(
            title="Концерт в Opera Leipzig",
            description="Великолепный концерт классической музыки",
            start_datetime=datetime(2024, 12, 15, 19, 0, tzinfo=timezone.utc),
            end_datetime=datetime(2024, 12, 15, 22, 0, tzinfo=timezone.utc),
            venue="Opera Leipzig",
            address="Augustusplatz 12",
            event_types={EventType.CONCERT}
        )
        
        # Act
        url = self.service.generate_google_calendar_url(event)
        
        # Assert
        assert url.startswith("https://calendar.google.com/calendar/render")
        assert "action=TEMPLATE" in url
        assert "20241215T190000Z/20241215T220000Z" in url
        # Проверяем основные компоненты (URL кодирует UTF-8)
        assert "text=" in url  # Название присутствует
        assert "location=Opera%20Leipzig%2C%20Augustusplatz%2012" in url
        assert "details=" in url  # Описание присутствует
    
    def test_generate_google_calendar_url_minimal_event(self):
        """Тест генерации URL для минимального события."""
        # Arrange
        event = Event(
            title="Простое мероприятие",
            description="",
            start_datetime=datetime(2024, 12, 15, 19, 0, tzinfo=timezone.utc),
            venue="",
            address="",
            event_types={EventType.OTHER}
        )
        
        # Act
        url = self.service.generate_google_calendar_url(event)
        
        # Assert
        assert url.startswith("https://calendar.google.com/calendar/render")
        assert "action=TEMPLATE" in url
        assert "20241215T190000Z/20241215T210000Z" in url  # +2 часа по умолчанию
        assert "text=" in url  # Название присутствует
        assert "location=" not in url  # Нет локации
        assert "details=" not in url  # Нет описания
    
    def test_generate_google_calendar_url_invalid_event(self):
        """Тест генерации URL для невалидного события."""
        # Arrange
        event = Event(
            title="",  # Пустое название
            description="",
            start_datetime=datetime(2024, 12, 15, 19, 0, tzinfo=timezone.utc),
            venue="",
            address="",
            event_types={EventType.OTHER}
        )
        
        # Act & Assert
        with pytest.raises(ValueError, match="Недостаточно данных для создания Google Calendar URL"):
            self.service.generate_google_calendar_url(event)
    
    def test_validate_calendar_data_complete(self):
        """Тест валидации полного события."""
        # Arrange
        event = Event(
            title="Полное мероприятие",
            description="Описание",
            start_datetime=datetime(2024, 12, 15, 19, 0, tzinfo=timezone.utc),
            end_datetime=datetime(2024, 12, 15, 22, 0, tzinfo=timezone.utc),
            venue="Место",
            address="Адрес",
            event_types={EventType.CONCERT}
        )
        
        # Act
        missing_fields = self.service.validate_calendar_data(event)
        
        # Assert
        assert missing_fields == []  # Все поля заполнены
    
    def test_validate_calendar_data_partial(self):
        """Тест валидации частично заполненного события."""
        # Arrange
        event = Event(
            title="Частичное мероприятие",
            description="",
            start_datetime=datetime(2024, 12, 15, 19, 0, tzinfo=timezone.utc),
            venue="",
            address="",
            event_types={EventType.OTHER}
        )
        
        # Act
        missing_fields = self.service.validate_calendar_data(event)
        
        # Assert
        expected_missing = [
            "место проведения",
            "время окончания (будет использовано +2 часа)"
        ]
        assert set(missing_fields) == set(expected_missing)
    
    def test_validate_calendar_data_empty_title(self):
        """Тест валидации события с пустым названием."""
        # Arrange
        event = Event(
            title="   ",  # Только пробелы
            description="Описание",
            start_datetime=datetime(2024, 12, 15, 19, 0, tzinfo=timezone.utc),
            end_datetime=datetime(2024, 12, 15, 22, 0, tzinfo=timezone.utc),
            venue="Место",
            address="Адрес",
            event_types={EventType.CONCERT}
        )
        
        # Act
        missing_fields = self.service.validate_calendar_data(event)
        
        # Assert
        assert "название мероприятия" in missing_fields
    
    def test_validate_calendar_data_no_start_datetime(self):
        """Тест валидации события без времени начала."""
        # Arrange
        event = Event(
            title="Мероприятие без времени",
            description="Описание",
            start_datetime=None,
            venue="Место",
            address="Адрес",
            event_types={EventType.OTHER}
        )
        
        # Act
        missing_fields = self.service.validate_calendar_data(event)
        
        # Assert
        assert "дата и время начала" in missing_fields