"""Unit tests for TelegramPostFormatter."""

import pytest
from datetime import datetime, timedelta
from unittest.mock import patch
from urllib.parse import unquote

from src.infrastructure.services.post_formatter import TelegramPostFormatter
from src.domain.entities.event import Event
from src.domain.value_objects.event_type import EventType


class TestTelegramPostFormatter:
    """Тесты TelegramPostFormatter."""
    
    def setup_method(self):
        """Настройка для каждого теста."""
        self.formatter = TelegramPostFormatter(timezone_name="Europe/Berlin")
    
    def test_format_event_preview_basic(self):
        """Тест базового форматирования предпросмотра."""
        # Arrange
        event = Event(
            title="Концерт Bach",
            venue="Gewandhaus Leipzig",
            start_datetime=datetime(2024, 3, 15, 19, 30)
        )
        event.add_event_type(EventType.CONCERT)
        
        # Act
        preview = self.formatter.format_event_preview(event)
        
        # Assert
        assert "🎵 <b>Концерт Bach</b>" in preview
        assert "📍 <b>Место:</b> Gewandhaus Leipzig" in preview
        assert "🗓 <b>Дата:</b> 15.03.2024" in preview
        assert "🕐 <b>Время:</b> 19:30" in preview
    
    def test_format_event_preview_with_all_fields(self):
        """Тест форматирования с полными данными."""
        # Arrange
        event = Event(
            title="Выставка современного искусства",
            venue="Музей изобразительных искусств",
            address="Katharinenstraße 10, 04109 Leipzig",
            start_datetime=datetime(2024, 3, 15, 10, 0),
            end_datetime=datetime(2024, 3, 15, 18, 0),
            price="15€",
            is_free=False,
            organizer_contact="info@museum.de",
            event_url="https://museum.de/exhibition",
            description="Выставка работ современных художников",
            age_restriction="12+"
        )
        event.add_event_type(EventType.EXHIBITION)
        
        # Act
        preview = self.formatter.format_event_preview(event)
        
        # Assert
        assert "🖼️ <b>Выставка современного искусства</b>" in preview
        assert "🏠 <b>Адрес:</b> Katharinenstraße 10, 04109 Leipzig" in preview
        assert "🕐 <b>Время:</b> 10:00 - 18:00" in preview
        assert "💰 <b>Цена:</b> 15€" in preview
        assert "📝 <b>Описание:</b> Выставка работ современных художников" in preview
        assert "🔞 <b>Возраст:</b> 12+" in preview
        assert "📞 <b>Контакты:</b> info@museum.de" in preview
        assert "🌐 <b>Сайт:</b> https://museum.de/exhibition" in preview
    
    def test_format_event_preview_free_event(self):
        """Тест форматирования бесплатного мероприятия."""
        # Arrange
        event = Event(
            title="Бесплатная лекция",
            venue="Библиотека",
            start_datetime=datetime(2024, 3, 15, 18, 0),
            is_free=True
        )
        event.add_event_type(EventType.LECTURE)
        
        # Act
        preview = self.formatter.format_event_preview(event)
        
        # Assert
        assert "💰 <b>Вход:</b> Бесплатно" in preview
        assert "📚" in preview  # Emoji для лекции
    
    def test_format_event_preview_multiple_types(self):
        """Тест форматирования с несколькими типами мероприятий."""
        # Arrange
        event = Event(
            title="Музыкальный фестиваль",
            venue="Центральный парк",
            start_datetime=datetime(2024, 3, 15, 16, 0)
        )
        event.add_event_type(EventType.CONCERT)
        event.add_event_type(EventType.FESTIVAL)
        
        # Act
        preview = self.formatter.format_event_preview(event)
        
        # Assert
        assert "🎵" in preview and "🎪" in preview  # Оба эмодзи (порядок может отличаться)
    
    def test_format_event_preview_no_emoji_fallback(self):
        """Тест fallback эмодзи когда нет типов мероприятий."""
        # Arrange
        event = Event(
            title="Мероприятие без типа",
            venue="Место",
            start_datetime=datetime(2024, 3, 15, 12, 0)
        )
        # Не добавляем типы мероприятий
        
        # Act
        preview = self.formatter.format_event_preview(event)
        
        # Assert
        assert "📅 <b>Мероприятие без типа</b>" in preview
    
    def test_format_event_post_same_as_preview(self):
        """Тест что format_event_post возвращает то же что и preview."""
        # Arrange
        event = Event(
            title="Тестовое мероприятие",
            venue="Тестовое место",
            start_datetime=datetime(2024, 3, 15, 20, 0)
        )
        
        # Act
        preview = self.formatter.format_event_preview(event)
        post = self.formatter.format_event_post(event)
        
        # Assert
        assert preview == post
    
    def test_generate_google_calendar_url_basic(self):
        """Тест генерации Google Calendar URL с базовыми данными."""
        # Arrange
        event = Event(
            title="Тестовое мероприятие",
            venue="Тестовое место",
            start_datetime=datetime(2024, 3, 15, 19, 30)
        )
        
        # Act
        url = self.formatter._generate_google_calendar_url(event)
        
        # Assert
        assert url is not None
        assert "calendar.google.com" in url
        assert "action=TEMPLATE" in url
        assert "20240315T193000" in url  # Start date format
        assert "20240315T213000" in url  # End date (2 hours later)
    
    def test_generate_google_calendar_url_with_end_time(self):
        """Тест генерации URL с указанным временем окончания."""
        # Arrange
        event = Event(
            title="Мероприятие с окончанием",
            venue="Место",
            start_datetime=datetime(2024, 3, 15, 19, 0),
            end_datetime=datetime(2024, 3, 15, 22, 0)
        )
        
        # Act
        url = self.formatter._generate_google_calendar_url(event)
        
        # Assert
        assert "20240315T190000" in url  # Start time
        assert "20240315T220000" in url  # End time
    
    def test_generate_google_calendar_url_missing_required_fields(self):
        """Тест что URL не генерируется при отсутствии обязательных полей."""
        # Arrange - событие без даты
        event = Event(
            title="Мероприятие без даты",
            venue="Место"
        )
        
        # Act
        url = self.formatter._generate_google_calendar_url(event)
        
        # Assert
        assert url is None
    
    def test_generate_google_calendar_url_with_description_and_price(self):
        """Тест генерации URL с описанием и ценой."""
        # Arrange
        event = Event(
            title="Концерт",
            venue="Зал",
            start_datetime=datetime(2024, 3, 15, 20, 0),
            description="Классический концерт",
            price="25€",
            organizer_contact="info@venue.com"
        )
        
        # Act
        url = self.formatter._generate_google_calendar_url(event)
        
        # Assert
        assert url is not None
        # Проверяем что описание закодировано в URL
        assert "details=" in url
    
    def test_format_session_cancelled_notification(self):
        """Тест форматирования уведомления об отмене сессии."""
        # Act
        notification = self.formatter.format_session_cancelled_notification("test_summary")
        
        # Assert
        assert "❌ <b>Предыдущая сессия отменена</b>" in notification
        assert "Начинаем новое извлечение данных" in notification
    
    def test_format_extraction_success_no_retries(self):
        """Тест форматирования успешного извлечения без повторов."""
        # Arrange
        event = Event(title="Тестовое мероприятие", venue="Место")
        
        # Act
        message = self.formatter.format_extraction_success(event, retry_count=0)
        
        # Assert
        assert "✅ <b>Данные извлечены</b>" in message
        assert "(попытка #" not in message
        assert "Тестовое мероприятие" in message
        assert "Место" in message
    
    def test_format_extraction_success_with_retries(self):
        """Тест форматирования успешного извлечения с повторами."""
        # Arrange
        event = Event(title="Мероприятие", venue="Зал")
        
        # Act
        message = self.formatter.format_extraction_success(event, retry_count=2)
        
        # Assert
        assert "✅ <b>Данные извлечены (попытка #3)</b>" in message
    
    def test_format_extraction_error_with_retries_available(self):
        """Тест форматирования ошибки когда есть еще попытки."""
        # Act
        message = self.formatter.format_extraction_error(
            error_message="Connection failed",
            retry_count=1,
            max_retries=3
        )
        
        # Assert
        assert "⚠️ <b>Ошибка извлечения данных</b>" in message
        assert "Попытка 2 из 3" in message
        assert "Повторяем попытку" in message
        assert "Connection failed" in message
    
    def test_format_extraction_error_max_retries_reached(self):
        """Тест форматирования ошибки когда попытки исчерпаны."""
        # Act
        message = self.formatter.format_extraction_error(
            error_message="Persistent error",
            retry_count=3,
            max_retries=3
        )
        
        # Assert
        assert "❌ <b>Не удалось извлечь данные</b>" in message
        assert "Все 3 попыток завершились ошибкой" in message
        assert "Попробуйте отправить другое изображение" in message
        assert "Persistent error" in message
    
    def test_format_field_updated(self):
        """Тест форматирования обновления поля."""
        # Act
        message = self.formatter.format_field_updated(
            field_name="title",
            old_value="Старое название",
            new_value="Новое название"
        )
        
        # Assert
        assert "✏️ <b>Поле обновлено</b>" in message
        assert "<b>Название:</b>" in message
        assert "Было: <i>Старое название</i>" in message
        assert "Стало: <b>Новое название</b>" in message
    
    def test_format_field_updated_unknown_field(self):
        """Тест форматирования обновления неизвестного поля."""
        # Act
        message = self.formatter.format_field_updated(
            field_name="unknown_field",
            old_value="old",
            new_value="new"
        )
        
        # Assert
        assert "<b>unknown_field:</b>" in message
    
    def test_format_publishing_success(self):
        """Тест форматирования успешной публикации."""
        # Arrange
        event = Event(title="Опубликованное мероприятие")
        
        # Act
        message = self.formatter.format_publishing_success(event, message_id=12345)
        
        # Assert
        assert "🎉 <b>Мероприятие опубликовано!</b>" in message
        assert "Опубликованное мероприятие" in message
        assert "ID сообщения: 12345" in message
    
    def test_format_missing_fields_warning(self):
        """Тест форматирования предупреждения о недостающих полях."""
        # Arrange
        missing_fields = ["дата и время начала", "место проведения"]
        
        # Act
        message = self.formatter.format_missing_fields_warning(missing_fields)
        
        # Assert
        assert "⚠️ <b>Внимание!</b>" in message
        assert "📅 дата и время начала" in message
        assert "📍 место проведения" in message
        assert "Для добавления в календарь" in message