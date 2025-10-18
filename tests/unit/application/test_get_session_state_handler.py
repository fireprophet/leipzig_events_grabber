"""Unit tests for GetSessionStateHandler."""

import pytest
from unittest.mock import AsyncMock, Mock
from datetime import datetime

from src.application.handlers.get_session_state_handler import GetSessionStateHandler
from src.application.queries.get_session_state import GetSessionStateQuery
from src.domain.entities.session import Session, SessionState
from src.domain.entities.event import Event
from src.domain.exceptions.session_exceptions import SessionExpiredError


@pytest.mark.asyncio
class TestGetSessionStateHandler:
    """Тесты GetSessionStateHandler."""
    
    def setup_method(self):
        """Настройка моков для каждого теста."""
        self.mock_session_repo = AsyncMock()
        self.mock_post_formatter = Mock()
        
        self.handler = GetSessionStateHandler(
            session_repository=self.mock_session_repo,
            post_formatter_service=self.mock_post_formatter
        )
    
    async def test_successful_get_session_state(self):
        """Тест успешного получения состояния сессии."""
        # Arrange
        session = Session(admin_id=123, chat_id=456)
        event = Event(
            title="Test Event",
            venue="Test Venue",
            start_datetime=datetime(2024, 3, 15, 19, 0)
        )
        session.set_event(event)
        session.transition_to(SessionState.EDITING_FIELDS)
        
        query = GetSessionStateQuery(
            session_id=session.id,
            admin_id=123
        )
        
        self.mock_session_repo.get_by_id = AsyncMock(return_value=session)
        self.mock_post_formatter.format_event_preview.return_value = "Preview text"
        
        # Act
        response = await self.handler.handle(query)
        
        # Assert
        assert response.session == session
        assert response.is_expired is False
        assert response.formatted_event_preview == "Preview text"
        assert "title" in response.editable_fields
        assert "venue" in response.editable_fields
        assert len(response.missing_calendar_fields) >= 0
        
        # Проверяем вызовы
        self.mock_session_repo.get_by_id.assert_called_once_with(session.id)
        self.mock_post_formatter.format_event_preview.assert_called_once_with(event)
    
    async def test_session_not_found(self):
        """Тест обработки несуществующей сессии."""
        # Arrange
        query = GetSessionStateQuery(
            session_id="nonexistent_id",
            admin_id=123
        )
        
        self.mock_session_repo.get_by_id = AsyncMock(return_value=None)
        
        # Act & Assert
        with pytest.raises(ValueError, match="Сессия nonexistent_id не найдена"):
            await self.handler.handle(query)
    
    async def test_unauthorized_access(self):
        """Тест проверки прав доступа к сессии."""
        # Arrange
        session = Session(admin_id=123, chat_id=456)
        
        query = GetSessionStateQuery(
            session_id=session.id,
            admin_id=999  # Другой админ
        )
        
        self.mock_session_repo.get_by_id.return_value = session
        
        # Act & Assert
        with pytest.raises(PermissionError, match="не имеет доступа к сессии"):
            await self.handler.handle(query)
    
    async def test_expired_session(self):
        """Тест обработки истекшей сессии."""
        # Arrange
        session = Session(admin_id=123, chat_id=456)
        session.expires_at = datetime.utcnow().replace(year=2020)  # Истекшая сессия
        
        query = GetSessionStateQuery(
            session_id=session.id,
            admin_id=123
        )
        
        self.mock_session_repo.get_by_id.return_value = session
        
        # Act & Assert
        with pytest.raises(SessionExpiredError, match="Сессия истекла"):
            await self.handler.handle(query)
        
        # Проверяем что сессия была удалена
        self.mock_session_repo.delete.assert_called_once_with(session.id)
        assert session.state == SessionState.EXPIRED
    
    async def test_session_without_event(self):
        """Тест получения состояния сессии без мероприятия."""
        # Arrange
        session = Session(admin_id=123, chat_id=456)
        session.transition_to(SessionState.PROCESSING_IMAGE)
        # НЕ устанавливаем event
        
        query = GetSessionStateQuery(
            session_id=session.id,
            admin_id=123
        )
        
        self.mock_session_repo.get_by_id.return_value = session
        
        # Act
        response = await self.handler.handle(query)
        
        # Assert
        assert response.session == session
        assert response.is_expired is False
        assert response.editable_fields == {}
        assert response.missing_calendar_fields == []
        assert response.formatted_event_preview is None
        
        # Проверяем что форматтер не вызывался
        self.mock_post_formatter.format_event_preview.assert_not_called()
    
    async def test_session_in_processing_state(self):
        """Тест получения состояния сессии в состоянии обработки."""
        # Arrange
        session = Session(admin_id=123, chat_id=456)
        session.transition_to(SessionState.PROCESSING_IMAGE)
        
        query = GetSessionStateQuery(
            session_id=session.id,
            admin_id=123
        )
        
        self.mock_session_repo.get_by_id.return_value = session
        
        # Act
        response = await self.handler.handle(query)
        
        # Assert
        assert response.session.state == SessionState.PROCESSING_IMAGE
        assert response.formatted_event_preview is None
    
    async def test_session_in_preview_state(self):
        """Тест получения состояния сессии в состоянии предпросмотра."""
        # Arrange
        session = Session(admin_id=123, chat_id=456)
        event = Event(
            title="Test Event",
            venue="Test Venue",
            start_datetime=datetime(2024, 3, 15, 19, 0)
        )
        session.set_event(event)
        session.transition_to(SessionState.PREVIEW)
        
        query = GetSessionStateQuery(
            session_id=session.id,
            admin_id=123
        )
        
        self.mock_session_repo.get_by_id.return_value = session
        self.mock_post_formatter.format_event_preview.return_value = "Final preview"
        
        # Act
        response = await self.handler.handle(query)
        
        # Assert
        assert response.session.state == SessionState.PREVIEW
        assert response.formatted_event_preview == "Final preview"
        
        # Проверяем что форматтер был вызван
        self.mock_post_formatter.format_event_preview.assert_called_once_with(event)
    
    async def test_post_formatter_exception_handling(self):
        """Тест обработки исключения в форматтере поста."""
        # Arrange
        session = Session(admin_id=123, chat_id=456)
        event = Event(title="Test Event")  # Может быть невалидное для форматирования
        session.set_event(event)
        session.transition_to(SessionState.EDITING_FIELDS)
        
        query = GetSessionStateQuery(
            session_id=session.id,
            admin_id=123
        )
        
        self.mock_session_repo.get_by_id.return_value = session
        self.mock_post_formatter.format_event_preview.side_effect = Exception("Formatting error")
        
        # Act
        response = await self.handler.handle(query)
        
        # Assert
        # Проверяем что исключение в форматтере не ломает весь запрос
        assert response.session == session
        assert response.formatted_event_preview is None
    
    async def test_missing_calendar_fields_calculation(self):
        """Тест расчета недостающих полей для календаря."""
        # Arrange
        session = Session(admin_id=123, chat_id=456)
        event = Event(title="Test Event")  # Неполные данные
        session.set_event(event)
        
        query = GetSessionStateQuery(
            session_id=session.id,
            admin_id=123
        )
        
        self.mock_session_repo.get_by_id.return_value = session
        
        # Act
        response = await self.handler.handle(query)
        
        # Assert
        # Проверяем что недостающие поля определены
        assert len(response.missing_calendar_fields) > 0
        assert "дата и время начала" in response.missing_calendar_fields
        assert "место проведения" in response.missing_calendar_fields