"""Unit tests for ExtractEventHandler."""

import pytest
from unittest.mock import AsyncMock, Mock
from datetime import datetime

from src.application.handlers.extract_event_handler import ExtractEventHandler
from src.application.commands.extract_event import ExtractEventCommand
from src.domain.entities.session import Session, SessionState, LLMExtraction
from src.domain.entities.event import Event
from src.domain.value_objects.event_type import EventType


@pytest.mark.asyncio
class TestExtractEventHandler:
    """Тесты ExtractEventHandler."""
    
    def setup_method(self):
        """Настройка моков для каждого теста."""
        self.mock_llm_service = Mock()
        self.mock_session_repo = AsyncMock()
        self.mock_analytics_repo = AsyncMock()
        self.mock_telegram_service = AsyncMock()
        
        self.handler = ExtractEventHandler(
            llm_service=self.mock_llm_service,
            session_repository=self.mock_session_repo,
            analytics_repository=self.mock_analytics_repo,
            telegram_service=self.mock_telegram_service,
            channel_id="@test_channel",
            max_retries=3,
            timeout_seconds=30
        )
    
    async def test_successful_extraction(self):
        """Тест успешного извлечения данных из изображения."""
        # Arrange
        command = ExtractEventCommand(
            admin_id=123,
            chat_id=456,
            image_data=b"fake_image_data",
            message_id=789
        )
        
        # Моки успешных ответов  
        self.mock_telegram_service.check_admin_permissions = AsyncMock(return_value=True)
        self.mock_session_repo.get_by_admin_id = AsyncMock(return_value=[])  # Нет активных сессий
        
        extracted_data = {
            "title": "Концерт Bach",
            "venue": "Gewandhaus",
            "start_datetime": "2024-03-15 19:00",
            "price": "25€",
            "event_types": ["концерт"]
        }
        
        analytics_data = LLMExtraction(
            timestamp=datetime.utcnow(),
            model_name="claude-3",
            prompt_version="v1.0",
            raw_response='{"title": "Концерт Bach"}',
            extracted_fields=extracted_data,
            processing_time_seconds=2.5
        )
        
        self.mock_llm_service.extract_event_data = AsyncMock(return_value=extracted_data)
        self.mock_llm_service.get_extraction_analytics = AsyncMock(return_value=analytics_data)
        
        # Act
        session_id = await self.handler.handle(command)
        
        # Assert
        assert session_id is not None
        
        # Проверяем вызовы
        self.mock_telegram_service.check_admin_permissions.assert_called_once_with(123, "@test_channel")
        self.mock_session_repo.get_by_admin_id.assert_called_once_with(123)
        self.mock_llm_service.extract_event_data.assert_called_once_with(b"fake_image_data")
        self.mock_session_repo.save.assert_called()
        
        # Проверяем что сессия была сохранена
        saved_session = self.mock_session_repo.save.call_args_list[-1][0][0]
        assert saved_session.admin_id == 123
        assert saved_session.chat_id == 456
        assert saved_session.state == SessionState.DISPLAYING_EXTRACTED
        assert saved_session.event is not None
        assert saved_session.event.title == "Концерт Bach"
        assert saved_session.event.venue == "Gewandhaus"
        assert EventType.CONCERT in saved_session.event.event_types
    
    async def test_admin_permission_denied(self):
        """Тест отказа в доступе не-администратору."""
        # Arrange
        command = ExtractEventCommand(
            admin_id=123,
            chat_id=456,
            image_data=b"fake_image_data"
        )
        
        self.mock_telegram_service.check_admin_permissions = AsyncMock(return_value=False)
        
        # Act & Assert
        with pytest.raises(PermissionError, match="не является администратором канала"):
            await self.handler.handle(command)
        
        # Проверяем что LLM не вызывался
        self.mock_llm_service.extract_event_data.assert_not_called()
        self.mock_session_repo.save.assert_not_called()
    
    async def test_cancel_existing_sessions(self):
        """Тест отмены существующих активных сессий."""
        # Arrange
        command = ExtractEventCommand(
            admin_id=123,
            chat_id=456,
            image_data=b"fake_image_data"
        )
        
        # Создаем существующую активную сессию
        existing_session = Session(admin_id=123, chat_id=456)
        existing_session.set_event(Event(title="Старое мероприятие"))
        existing_session.add_bot_message("Старое сообщение", 111)
        
        self.mock_telegram_service.check_admin_permissions = AsyncMock(return_value=True)
        self.mock_session_repo.get_by_admin_id = AsyncMock(return_value=[existing_session])
        
        extracted_data = {"title": "Новое мероприятие", "venue": "Новое место"}
        
        analytics_data = LLMExtraction(
            timestamp=datetime.utcnow(),
            model_name="claude-3",
            prompt_version="v1.0", 
            raw_response='{"title": "Новое мероприятие"}',
            extracted_fields=extracted_data,
            processing_time_seconds=2.5
        )
        
        self.mock_llm_service.extract_event_data = AsyncMock(return_value=extracted_data)
        self.mock_llm_service.get_extraction_analytics = AsyncMock(return_value=analytics_data)
        
        # Act
        session_id = await self.handler.handle(command)
        
        # Assert
        # Проверяем что отправлено уведомление об отмене
        self.mock_telegram_service.send_message.assert_called_once()
        notification = self.mock_telegram_service.send_message.call_args[1]["text"]
        assert "Предыдущая сессия отменена" in notification
        
        # Проверяем что старые сообщения удалены
        self.mock_telegram_service.delete_messages.assert_called_once_with(456, [111])
        
        # Проверяем что старая сессия сохранена в аналитику и удалена
        self.mock_analytics_repo.save_completed_session.assert_called_once_with(existing_session)
        self.mock_session_repo.delete.assert_called()
    
    async def test_llm_extraction_with_retry(self):
        """Тест retry логики при ошибках LLM."""
        # Arrange
        command = ExtractEventCommand(
            admin_id=123,
            chat_id=456,
            image_data=b"fake_image_data"
        )
        
        self.mock_telegram_service.check_admin_permissions = AsyncMock(return_value=True)
        self.mock_session_repo.get_by_admin_id = AsyncMock(return_value=[])
        
        # Первые два вызова падают, третий успешен
        self.mock_llm_service.extract_event_data = AsyncMock(side_effect=[
            ConnectionError("Connection failed"),
            TimeoutError("Request timeout"),
            {"title": "Success after retries", "venue": "Test Venue"}
        ])
        analytics_data = LLMExtraction(
            timestamp=datetime.utcnow(),
            model_name="claude-3",
            prompt_version="v1.0",
            raw_response='{"title": "Success after retries"}', 
            extracted_fields={"title": "Success after retries", "venue": "Test Venue"},
            processing_time_seconds=2.5
        )
        self.mock_llm_service.get_extraction_analytics = AsyncMock(return_value=analytics_data)
        
        # Act
        session_id = await self.handler.handle(command)
        
        # Assert
        assert session_id is not None
        
        # Проверяем что было 3 попытки
        assert self.mock_llm_service.extract_event_data.call_count == 3
        
        # Проверяем что итоговая сессия успешная
        saved_session = self.mock_session_repo.save.call_args_list[-1][0][0]
        assert saved_session.event.title == "Success after retries"
        assert saved_session.retry_count == 2  # 2 неуспешные попытки
    
    async def test_llm_extraction_max_retries_exceeded(self):
        """Тест превышения максимального количества попыток LLM."""
        # Arrange
        command = ExtractEventCommand(
            admin_id=123,
            chat_id=456,
            image_data=b"fake_image_data"
        )
        
        self.mock_telegram_service.check_admin_permissions = AsyncMock(return_value=True)
        self.mock_session_repo.get_by_admin_id = AsyncMock(return_value=[])
        
        # Все попытки падают
        self.mock_llm_service.extract_event_data = AsyncMock(side_effect=ConnectionError("Persistent error"))
        
        # Act & Assert
        with pytest.raises(Exception, match="Не удалось извлечь данные мероприятия после 3 попыток"):
            await self.handler.handle(command)
        
        # Проверяем что было максимальное количество попыток
        assert self.mock_llm_service.extract_event_data.call_count == 3
    
    def test_create_event_from_data(self):
        """Тест создания Event из извлеченных данных."""
        # Arrange
        extracted_data = {
            "title": "Тестовый концерт",
            "venue": "Тестовый зал",
            "address": "Тестовый адрес 123",
            "start_datetime": "2024-03-15 19:00",
            "price": "30€",
            "is_free": False,
            "organizer_contact": "+49123456789",
            "description": "Описание мероприятия",
            "event_types": ["концерт", "музыка"]
        }
        
        # Act
        event = self.handler._create_event_from_data(extracted_data)
        
        # Assert
        assert event.title == "Тестовый концерт"
        assert event.venue == "Тестовый зал"
        assert event.address == "Тестовый адрес 123"
        assert event.price == "30€"
        assert event.is_free is False
        assert event.organizer_contact == "+49123456789"
        assert event.description == "Описание мероприятия"
        
        # Проверяем что start_datetime было правильно распарсено
        assert event.start_datetime is not None
        assert event.start_datetime.year == 2024
        assert event.start_datetime.month == 3
        assert event.start_datetime.day == 15
        assert event.start_datetime.hour == 19
        
        # Проверяем типы мероприятий
        assert EventType.CONCERT in event.event_types
    
    def test_parse_datetime_formats(self):
        """Тест парсинга различных форматов даты и времени."""
        # Arrange & Act & Assert
        assert self.handler._parse_datetime("2024-03-15 19:00:00") is not None
        assert self.handler._parse_datetime("2024-03-15 19:00") is not None
        assert self.handler._parse_datetime("15.03.2024 19:00") is not None
        assert self.handler._parse_datetime("15/03/2024 19:00") is not None
        assert self.handler._parse_datetime("2024-03-15") is not None
        assert self.handler._parse_datetime("invalid_date") is None
        assert self.handler._parse_datetime("") is None
        assert self.handler._parse_datetime(None) is None