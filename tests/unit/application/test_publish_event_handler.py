"""Unit tests for PublishEventHandler."""

import pytest
from unittest.mock import AsyncMock, Mock
from datetime import datetime

from src.application.handlers.publish_event_handler import PublishEventHandler
from src.application.commands.publish_event import PublishEventCommand
from src.domain.entities.session import Session, SessionState
from src.domain.entities.event import Event
from src.domain.exceptions.session_exceptions import SessionExpiredError, SessionStateError


@pytest.mark.asyncio
class TestPublishEventHandler:
    """Тесты PublishEventHandler."""
    
    def setup_method(self):
        """Настройка моков для каждого теста."""
        self.mock_session_repo = AsyncMock()
        self.mock_event_repo = AsyncMock()
        self.mock_analytics_repo = AsyncMock()
        self.mock_telegram_service = AsyncMock()
        self.mock_post_formatter = Mock()
        
        self.handler = PublishEventHandler(
            session_repository=self.mock_session_repo,
            event_repository=self.mock_event_repo,
            analytics_repository=self.mock_analytics_repo,
            telegram_service=self.mock_telegram_service,
            post_formatter_service=self.mock_post_formatter,
            channel_id="@test_channel"
        )
    
    async def test_successful_publish(self):
        """Тест успешной публикации мероприятия."""
        # Arrange
        session = Session(admin_id=123, chat_id=456)
        event = Event(
            title="Концерт Bach",
            venue="Gewandhaus",
            start_datetime=datetime(2024, 3, 15, 19, 0)
        )
        session.set_event(event)
        session.transition_to(SessionState.PREVIEW)
        session.original_image_data = b"fake_image"
        session.add_bot_message("Test message 1", 111)
        session.add_bot_message("Test message 2", 222)
        
        command = PublishEventCommand(
            session_id=session.id,
            admin_id=123
        )
        
        self.mock_session_repo.get_by_id.return_value = session
        self.mock_post_formatter.format_event_post.return_value = "Formatted post text"
        self.mock_telegram_service.publish_post.return_value = 999  # message_id
        self.mock_event_repo.save.return_value = "event_123"
        
        # Act
        event_id = await self.handler.handle(command)
        
        # Assert
        assert event_id == "event_123"
        
        # Проверяем вызовы
        self.mock_post_formatter.format_event_post.assert_called_once_with(event)
        self.mock_telegram_service.publish_post.assert_called_once_with(
            channel_id="@test_channel",
            text="Formatted post text",
            image_data=b"fake_image"
        )
        self.mock_event_repo.save.assert_called_once_with(event)
        self.mock_telegram_service.delete_messages.assert_called_once_with(123, [111, 222])
        self.mock_analytics_repo.save_completed_session.assert_called_once_with(session)
        self.mock_session_repo.delete.assert_called_once_with(session.id)
        
        # Проверяем финальное состояние сессии
        assert session.state == SessionState.PUBLISHED
    
    async def test_session_not_found(self):
        """Тест обработки несуществующей сессии."""
        # Arrange
        command = PublishEventCommand(
            session_id="nonexistent_id",
            admin_id=123
        )
        
        self.mock_session_repo.get_by_id.return_value = None
        
        # Act & Assert
        with pytest.raises(ValueError, match="Сессия nonexistent_id не найдена"):
            await self.handler.handle(command)
    
    async def test_unauthorized_access(self):
        """Тест проверки прав доступа к сессии."""
        # Arrange
        session = Session(admin_id=123, chat_id=456)
        
        command = PublishEventCommand(
            session_id=session.id,
            admin_id=999  # Другой админ
        )
        
        self.mock_session_repo.get_by_id.return_value = session
        
        # Act & Assert
        with pytest.raises(PermissionError, match="не имеет доступа к сессии"):
            await self.handler.handle(command)
        
        # Проверяем что публикация не произошла
        self.mock_telegram_service.publish_post.assert_not_called()
    
    async def test_expired_session(self):
        """Тест обработки истекшей сессии."""
        # Arrange
        session = Session(admin_id=123, chat_id=456)
        session.expires_at = datetime.utcnow().replace(year=2020)  # Истекшая сессия
        
        command = PublishEventCommand(
            session_id=session.id,
            admin_id=123
        )
        
        self.mock_session_repo.get_by_id.return_value = session
        
        # Act & Assert
        with pytest.raises(SessionExpiredError, match="Сессия истекла"):
            await self.handler.handle(command)
        
        # Проверяем что сессия была удалена
        self.mock_session_repo.delete.assert_called_once_with(session.id)
    
    async def test_invalid_session_state(self):
        """Тест попытки публикации в неподходящем состоянии."""
        # Arrange
        session = Session(admin_id=123, chat_id=456)
        session.transition_to(SessionState.EDITING_FIELDS)  # Не PREVIEW состояние
        
        command = PublishEventCommand(
            session_id=session.id,
            admin_id=123
        )
        
        self.mock_session_repo.get_by_id.return_value = session
        
        # Act & Assert
        with pytest.raises(SessionStateError, match="Нельзя публиковать в состоянии"):
            await self.handler.handle(command)
    
    async def test_invalid_event_data(self):
        """Тест попытки публикации невалидного мероприятия."""
        # Arrange
        session = Session(admin_id=123, chat_id=456)
        event = Event()  # Пустое мероприятие (невалидное)
        session.set_event(event)
        session.transition_to(SessionState.PREVIEW)
        
        command = PublishEventCommand(
            session_id=session.id,
            admin_id=123
        )
        
        self.mock_session_repo.get_by_id.return_value = session
        
        # Act & Assert
        with pytest.raises(ValueError, match="Мероприятие не готово к публикации"):
            await self.handler.handle(command)
    
    async def test_telegram_publish_failure(self):
        """Тест обработки ошибки публикации в Telegram."""
        # Arrange
        session = Session(admin_id=123, chat_id=456)
        event = Event(
            title="Test Event",
            venue="Test Venue",
            start_datetime=datetime(2024, 3, 15, 19, 0)
        )
        session.set_event(event)
        session.transition_to(SessionState.PREVIEW)
        
        command = PublishEventCommand(
            session_id=session.id,
            admin_id=123
        )
        
        self.mock_session_repo.get_by_id.return_value = session
        self.mock_post_formatter.format_event_post.return_value = "Formatted post"
        self.mock_telegram_service.publish_post.side_effect = Exception("Telegram API error")
        
        # Act & Assert
        with pytest.raises(Exception, match="Не удалось опубликовать мероприятие в канал"):
            await self.handler.handle(command)
        
        # Проверяем что в БД не сохранилось
        self.mock_event_repo.save.assert_not_called()
    
    async def test_database_save_failure(self):
        """Тест обработки ошибки сохранения в БД."""
        # Arrange
        session = Session(admin_id=123, chat_id=456)
        event = Event(
            title="Test Event",
            venue="Test Venue", 
            start_datetime=datetime(2024, 3, 15, 19, 0)
        )
        session.set_event(event)
        session.transition_to(SessionState.PREVIEW)
        
        command = PublishEventCommand(
            session_id=session.id,
            admin_id=123
        )
        
        self.mock_session_repo.get_by_id.return_value = session
        self.mock_post_formatter.format_event_post.return_value = "Formatted post"
        self.mock_telegram_service.publish_post.return_value = 999
        self.mock_event_repo.save.side_effect = Exception("Database error")
        
        # Act & Assert
        with pytest.raises(Exception, match="опубликовано в канал, но не удалось сохранить в БД"):
            await self.handler.handle(command)
        
        # Проверяем что в Telegram опубликовалось
        self.mock_telegram_service.publish_post.assert_called_once()
    
    async def test_cleanup_chat_failure_not_critical(self):
        """Тест что ошибка очистки чата не критична."""
        # Arrange
        session = Session(admin_id=123, chat_id=456)
        event = Event(
            title="Test Event",
            venue="Test Venue",
            start_datetime=datetime(2024, 3, 15, 19, 0)
        )
        session.set_event(event)
        session.transition_to(SessionState.PREVIEW)
        session.add_bot_message("Test message", 111)
        
        command = PublishEventCommand(
            session_id=session.id,
            admin_id=123
        )
        
        self.mock_session_repo.get_by_id.return_value = session
        self.mock_post_formatter.format_event_post.return_value = "Formatted post"
        self.mock_telegram_service.publish_post.return_value = 999
        self.mock_event_repo.save.return_value = "event_123"
        self.mock_telegram_service.delete_messages.side_effect = Exception("Delete error")
        
        # Act
        event_id = await self.handler.handle(command)
        
        # Assert
        # Проверяем что публикация прошла успешно, несмотря на ошибку очистки
        assert event_id == "event_123"
        assert session.state == SessionState.PUBLISHED
        
        # Проверяем что основные операции выполнились
        self.mock_telegram_service.publish_post.assert_called_once()
        self.mock_event_repo.save.assert_called_once()
    
    async def test_analytics_save_failure_not_critical(self):
        """Тест что ошибка сохранения аналитики не критична."""
        # Arrange
        session = Session(admin_id=123, chat_id=456)
        event = Event(
            title="Test Event",
            venue="Test Venue",
            start_datetime=datetime(2024, 3, 15, 19, 0)
        )
        session.set_event(event)
        session.transition_to(SessionState.PREVIEW)
        
        command = PublishEventCommand(
            session_id=session.id,
            admin_id=123
        )
        
        self.mock_session_repo.get_by_id.return_value = session
        self.mock_post_formatter.format_event_post.return_value = "Formatted post"
        self.mock_telegram_service.publish_post.return_value = 999
        self.mock_event_repo.save.return_value = "event_123"
        self.mock_analytics_repo.save_completed_session.side_effect = Exception("Analytics error")
        
        # Act
        event_id = await self.handler.handle(command)
        
        # Assert
        # Проверяем что публикация прошла успешно, несмотря на ошибку аналитики
        assert event_id == "event_123"
        assert session.state == SessionState.PUBLISHED