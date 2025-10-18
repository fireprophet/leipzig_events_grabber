"""Unit tests for UpdateEventFieldHandler."""

import pytest
from unittest.mock import AsyncMock, Mock
from datetime import datetime

from src.application.handlers.update_event_field_handler import UpdateEventFieldHandler
from src.application.commands.update_event_field import UpdateEventFieldCommand
from src.domain.entities.session import Session, SessionState
from src.domain.entities.event import Event
from src.domain.value_objects.event_type import EventType
from src.domain.exceptions.session_exceptions import SessionExpiredError, SessionStateError


@pytest.mark.asyncio
class TestUpdateEventFieldHandler:
    """Тесты UpdateEventFieldHandler."""
    
    def setup_method(self):
        """Настройка моков для каждого теста."""
        self.mock_session_repo = AsyncMock()
        self.mock_telegram_service = AsyncMock()
        
        self.handler = UpdateEventFieldHandler(
            session_repository=self.mock_session_repo,
            telegram_service=self.mock_telegram_service
        )
    
    async def test_successful_field_update(self):
        """Тест успешного обновления поля."""
        # Arrange
        session = Session(admin_id=123, chat_id=456)
        event = Event(title="Старое название", venue="Старое место")
        session.set_event(event)
        session.transition_to(SessionState.DISPLAYING_EXTRACTED)
        
        command = UpdateEventFieldCommand(
            session_id=session.id,
            admin_id=123,
            field_name="title",
            new_value="Новое название"
        )
        
        self.mock_session_repo.get_by_id.return_value = session
        
        # Act
        await self.handler.handle(command)
        
        # Assert
        assert session.event.title == "Новое название"
        assert session.state == SessionState.EDITING_FIELDS
        
        # Проверяем что корректировка была записана
        assert len(session.field_corrections) == 1
        correction = session.field_corrections[0]
        assert correction.field_name == "title"
        assert correction.original_value == "Старое название"
        assert correction.corrected_value == "Новое название"
        
        # Проверяем что сессия была сохранена
        self.mock_session_repo.save.assert_called_once_with(session)
    
    async def test_session_not_found(self):
        """Тест обработки несуществующей сессии."""
        # Arrange
        command = UpdateEventFieldCommand(
            session_id="nonexistent_id",
            admin_id=123,
            field_name="title",
            new_value="New Value"
        )
        
        self.mock_session_repo.get_by_id.return_value = None
        
        # Act & Assert
        with pytest.raises(ValueError, match="Сессия nonexistent_id не найдена"):
            await self.handler.handle(command)
    
    async def test_unauthorized_access(self):
        """Тест проверки прав доступа к сессии."""
        # Arrange
        session = Session(admin_id=123, chat_id=456)
        
        command = UpdateEventFieldCommand(
            session_id=session.id,
            admin_id=999,  # Другой админ
            field_name="title",
            new_value="Hacked Value"
        )
        
        self.mock_session_repo.get_by_id.return_value = session
        
        # Act & Assert
        with pytest.raises(PermissionError, match="не имеет доступа к сессии"):
            await self.handler.handle(command)
        
        # Проверяем что сессия не была изменена
        self.mock_session_repo.save.assert_not_called()
    
    async def test_expired_session(self):
        """Тест обработки истекшей сессии."""
        # Arrange
        session = Session(admin_id=123, chat_id=456)
        session.expires_at = datetime.utcnow().replace(year=2020)  # Истекшая сессия
        
        command = UpdateEventFieldCommand(
            session_id=session.id,
            admin_id=123,
            field_name="title",
            new_value="New Value"
        )
        
        self.mock_session_repo.get_by_id.return_value = session
        
        # Act & Assert
        with pytest.raises(SessionExpiredError, match="Сессия истекла"):
            await self.handler.handle(command)
        
        # Проверяем что сессия была удалена
        self.mock_session_repo.delete.assert_called_once_with(session.id)
    
    async def test_invalid_session_state(self):
        """Тест попытки редактирования в неподходящем состоянии."""
        # Arrange
        session = Session(admin_id=123, chat_id=456)
        session.transition_to(SessionState.PUBLISHED)  # Неподходящее состояние
        
        command = UpdateEventFieldCommand(
            session_id=session.id,
            admin_id=123,
            field_name="title",
            new_value="New Value"
        )
        
        self.mock_session_repo.get_by_id.return_value = session
        
        # Act & Assert
        with pytest.raises(SessionStateError, match="Нельзя редактировать поля в состоянии"):
            await self.handler.handle(command)
    
    async def test_no_event_in_session(self):
        """Тест попытки редактирования при отсутствии мероприятия в сессии."""
        # Arrange
        session = Session(admin_id=123, chat_id=456)
        session.transition_to(SessionState.DISPLAYING_EXTRACTED)
        # НЕ устанавливаем event
        
        command = UpdateEventFieldCommand(
            session_id=session.id,
            admin_id=123,
            field_name="title",
            new_value="New Value"
        )
        
        self.mock_session_repo.get_by_id.return_value = session
        
        # Act & Assert
        with pytest.raises(ValueError, match="В сессии отсутствует мероприятие для редактирования"):
            await self.handler.handle(command)
    
    async def test_update_event_types(self):
        """Тест обновления типов мероприятия."""
        # Arrange
        session = Session(admin_id=123, chat_id=456)
        event = Event(title="Test Event")
        event.add_event_type(EventType.OTHER)
        session.set_event(event)
        session.transition_to(SessionState.DISPLAYING_EXTRACTED)
        
        command = UpdateEventFieldCommand(
            session_id=session.id,
            admin_id=123,
            field_name="event_types",
            new_value=["концерт", "лекция"]  # Используем валидные типы
        )
        
        self.mock_session_repo.get_by_id.return_value = session
        
        # Act
        await self.handler.handle(command)
        
        # Assert
        # Проверяем что старый тип удален и добавлены новые
        assert EventType.OTHER not in session.event.event_types
        assert EventType.CONCERT in session.event.event_types
        assert EventType.LECTURE in session.event.event_types
        
        # Проверяем корректировку
        correction = session.field_corrections[0]
        assert correction.field_name == "event_types"
        assert EventType.OTHER in correction.original_value
    
    async def test_update_event_types_with_invalid_type(self):
        """Тест обновления типов мероприятия с неизвестным типом."""
        # Arrange
        session = Session(admin_id=123, chat_id=456)
        event = Event(title="Test Event")
        session.set_event(event)
        session.transition_to(SessionState.DISPLAYING_EXTRACTED)
        
        command = UpdateEventFieldCommand(
            session_id=session.id,
            admin_id=123,
            field_name="event_types",
            new_value=["концерт", "unknown_type"]
        )
        
        self.mock_session_repo.get_by_id.return_value = session
        
        # Act
        await self.handler.handle(command)
        
        # Assert
        # Проверяем что неизвестный тип заменен на OTHER
        assert EventType.CONCERT in session.event.event_types
        assert EventType.OTHER in session.event.event_types
        assert len(session.event.event_types) == 2
    
    async def test_update_datetime_field(self):
        """Тест обновления поля даты и времени."""
        # Arrange
        session = Session(admin_id=123, chat_id=456)
        event = Event(title="Test Event")
        old_datetime = datetime(2024, 1, 1, 10, 0)
        event.start_datetime = old_datetime
        session.set_event(event)
        session.transition_to(SessionState.DISPLAYING_EXTRACTED)
        
        new_datetime = datetime(2024, 3, 15, 19, 0)
        command = UpdateEventFieldCommand(
            session_id=session.id,
            admin_id=123,
            field_name="start_datetime",
            new_value=new_datetime
        )
        
        self.mock_session_repo.get_by_id.return_value = session
        
        # Act
        await self.handler.handle(command)
        
        # Assert
        assert session.event.start_datetime == new_datetime
        
        # Проверяем корректировку
        correction = session.field_corrections[0]
        assert correction.field_name == "start_datetime"
        assert correction.original_value == old_datetime
        assert correction.corrected_value == new_datetime
    
    async def test_update_boolean_field(self):
        """Тест обновления булевого поля."""
        # Arrange
        session = Session(admin_id=123, chat_id=456)
        event = Event(title="Test Event", price="10€", is_free=False)
        session.set_event(event)
        session.transition_to(SessionState.DISPLAYING_EXTRACTED)
        
        command = UpdateEventFieldCommand(
            session_id=session.id,
            admin_id=123,
            field_name="is_free",
            new_value=True
        )
        
        self.mock_session_repo.get_by_id.return_value = session
        
        # Act
        await self.handler.handle(command)
        
        # Assert
        assert session.event.is_free is True
        assert session.event.price is None  # Должно очиститься при установке is_free=True