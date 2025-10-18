"""Unit tests for Event entity."""

import pytest
from datetime import datetime
from src.domain.entities.event import Event
from src.domain.value_objects.event_type import EventType
from src.domain.exceptions.event_exceptions import EventValidationError


class TestEvent:
    """Тесты Event entity."""
    
    def test_create_empty_event(self):
        """Тест создания пустого мероприятия."""
        event = Event()
        
        assert event.id is not None
        assert event.title == ""
        assert len(event.event_types) == 0
        assert event.primary_event_type == EventType.OTHER
        assert event.emojis == "📅"
        assert not event.is_valid_basic()
    
    def test_add_event_types(self):
        """Тест добавления типов мероприятия."""
        event = Event()
        
        event.add_event_type(EventType.CONCERT)
        event.add_event_type(EventType.NETWORKING)
        
        assert EventType.CONCERT in event.event_types
        assert EventType.NETWORKING in event.event_types
        assert len(event.event_types) == 2
        
        # Проверяем эмодзи (должны быть отсортированы)
        assert "🎵" in event.emojis
        assert "🤝" in event.emojis
    
    def test_remove_event_type(self):
        """Тест удаления типа мероприятия."""
        event = Event()
        event.add_event_type(EventType.CONCERT)
        event.add_event_type(EventType.LECTURE)
        
        event.remove_event_type(EventType.CONCERT)
        
        assert EventType.CONCERT not in event.event_types
        assert EventType.LECTURE in event.event_types
        assert event.primary_event_type == EventType.LECTURE
    
    def test_basic_validation(self):
        """Тест базовой валидации мероприятия."""
        event = Event()
        
        # Пустое мероприятие невалидно
        assert not event.is_valid_basic()
        
        # Добавляем обязательные поля
        event.title = "Концерт Bach"
        assert not event.is_valid_basic()  # нет даты
        
        event.start_datetime = datetime(2024, 3, 15, 19, 0)
        assert not event.is_valid_basic()  # нет места
        
        event.venue = "Gewandhaus"
        assert event.is_valid_basic()  # теперь валидно
    
    def test_calendar_validation(self):
        """Тест валидации для календаря."""
        event = Event(
            title="Концерт",
            start_datetime=datetime(2024, 3, 15, 19, 0),
            venue="Gewandhaus"
        )
        
        assert event.validate_for_calendar()
        
        # Проверяем генерацию календарных данных
        calendar_data = event.get_calendar_data()
        assert calendar_data.title == "Концерт"
        assert calendar_data.location == "Gewandhaus"
    
    def test_missing_calendar_fields(self):
        """Тест определения недостающих полей для календаря."""
        event = Event()
        
        missing = event.get_missing_calendar_fields()
        assert "название мероприятия" in missing
        assert "дата и время начала" in missing
        assert "место проведения" in missing
    
    def test_update_field(self):
        """Тест обновления полей."""
        event = Event()
        initial_updated_at = event.updated_at
        
        # Небольшая задержка чтобы время изменилось
        import time
        time.sleep(0.001)
        
        event.update_field("title", "Новое название")
        
        assert event.title == "Новое название"
        assert event.updated_at > initial_updated_at
    
    def test_update_invalid_field(self):
        """Тест обновления несуществующего поля."""
        event = Event()
        
        with pytest.raises(ValueError, match="Поле 'invalid_field' не существует"):
            event.update_field("invalid_field", "value")
    
    def test_price_display(self):
        """Тест отображения цены."""
        event = Event()
        
        assert event.get_display_price() == "Цена не указана"
        
        event.is_free = True
        assert event.get_display_price() == "Бесплатно"
        
        event.is_free = False
        event.price = "20€"
        assert event.get_display_price() == "20€"
    
    def test_free_event_clears_price(self):
        """Тест очистки цены при установке бесплатного мероприятия."""
        event = Event()
        event.price = "50€"
        
        event.update_field("is_free", True)
        
        assert event.is_free is True
        assert event.price is None