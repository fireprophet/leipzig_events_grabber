"""End-to-end integration tests for main application workflows."""

import pytest
from datetime import datetime, timezone
from unittest.mock import AsyncMock, Mock

from src.application.commands.extract_event import ExtractEventCommand
from src.application.commands.update_event_field import UpdateEventFieldCommand  
from src.application.commands.publish_event import PublishEventCommand
from src.application.handlers.extract_event_handler import ExtractEventHandler
from src.application.handlers.update_event_field_handler import UpdateEventFieldHandler
from src.application.handlers.publish_event_handler import PublishEventHandler
from src.application.queries.get_session_state import GetSessionStateQuery
from src.application.handlers.get_session_state_handler import GetSessionStateHandler
from src.application.interfaces.services import LLMServiceInterface, TelegramServiceInterface, PostFormatterServiceInterface

from src.domain.entities.session import Session, SessionState
from src.domain.entities.event import Event
from src.domain.value_objects.event_type import EventType
from src.application.interfaces.repositories import (
    EventRepositoryInterface,
    SessionRepositoryInterface,
    AnalyticsRepositoryInterface
)


@pytest.mark.asyncio
class TestEventExtractionWorkflow:
    """Тесты полного workflow извлечения события."""
    
    async def test_complete_event_extraction_workflow(
        self,
        event_repository: EventRepositoryInterface,
        session_repository: SessionRepositoryInterface,
        analytics_repository: AnalyticsRepositoryInterface
    ):
        """Тест полного процесса извлечения события от изображения до сохранения."""
        # Arrange
        admin_id, chat_id = 12345, -67890
        image_data = b"fake_image_data_for_testing"
        
        # Mock services
        mock_llm_service = AsyncMock()
        mock_llm_service.extract_event_data.return_value = {
            "title": "Концерт Баха в соборе",
            "description": "Классическая музыка в историческом месте",
            "start_datetime": "2024-12-20T19:00:00Z",
            "end_datetime": "2024-12-20T21:00:00Z", 
            "venue": "Thomaskirche",
            "address": "Thomaskirchhof 18, Leipzig",
            "event_types": ["концерт"],
            "price": "15-25 EUR",
            "organizer_contact": "info@thomaskirche.org"
        }
        
        from src.domain.entities.session import LLMExtraction
        mock_analytics = LLMExtraction(
            timestamp=datetime.now(timezone.utc),
            model_name="claude-3-haiku",
            prompt_version="v1.0",
            raw_response="Mock LLM response",
            extracted_fields={"title": "Концерт Баха в соборе"},
            processing_time_seconds=2.5,
            confidence_score=0.89
        )
        mock_llm_service.get_extraction_analytics.return_value = mock_analytics
        
        mock_telegram_service = AsyncMock()
        mock_telegram_service.check_admin_permissions.return_value = True
        mock_telegram_service.cancel_active_sessions.return_value = None
        mock_telegram_service.send_extraction_result.return_value = 200
        
        # Create handler
        handler = ExtractEventHandler(
            llm_service=mock_llm_service,
            session_repository=session_repository,
            analytics_repository=analytics_repository,
            telegram_service=mock_telegram_service,
            channel_id="@test_channel"
        )
        
        # Act - запускаем извлечение события
        command = ExtractEventCommand(
            admin_id=admin_id,
            chat_id=chat_id,
            image_data=image_data,
            message_id=100
        )
        
        session_id = await handler.handle(command)
        
        # Assert - проверяем что session_id возвращен
        assert session_id is not None
        assert isinstance(session_id, str)
        
        # Assert - проверяем что сессия создана с правильными данными
        session = await session_repository.get_by_id(session_id)
        assert session is not None
        assert session.admin_id == admin_id
        assert session.chat_id == chat_id
        assert session.state == SessionState.DISPLAYING_EXTRACTED
        assert session.event is not None
        assert session.event.title == "Концерт Баха в соборе"
        assert session.event.venue == "Thomaskirche"
        assert session.event.address == "Thomaskirchhof 18, Leipzig"
        assert EventType.CONCERT in session.event.event_types
    
    async def test_event_field_update_workflow(
        self,
        session_repository: SessionRepositoryInterface
    ):
        """Тест workflow обновления полей события."""
        # Arrange - создаем сессию с событием
        admin_id, chat_id = 11111, -22222
        initial_event = Event(
            title="Первоначальное название",
            description="Первоначальное описание",
            venue="Первоначальное место",
            start_datetime=datetime(2024, 12, 15, 19, 0, tzinfo=timezone.utc)
        )
        
        session = Session(
            admin_id=admin_id,
            chat_id=chat_id,
            state=SessionState.EDITING_FIELDS
        )
        session.set_event(initial_event)
        await session_repository.save(session)
        
        # Mock telegram service
        mock_telegram_service = AsyncMock()
        mock_telegram_service.send_field_update_confirmation.return_value = 201
        
        # Create handler  
        handler = UpdateEventFieldHandler(
            session_repository=session_repository,
            telegram_service=mock_telegram_service
        )
        
        # Act - обновляем название
        title_command = UpdateEventFieldCommand(
            session_id=session.id,
            admin_id=admin_id,
            field_name="title",
            new_value="Обновленное название события"
        )
        await handler.handle(title_command)
        
        # Act - обновляем описание
        description_command = UpdateEventFieldCommand(
            session_id=session.id,
            admin_id=admin_id,
            field_name="description", 
            new_value="Полностью новое описание события"
        )
        await handler.handle(description_command)
        
        # Assert - проверяем обновленную сессию
        updated_session = await session_repository.get_by_id(session.id)
        assert updated_session is not None
        assert updated_session.event.title == "Обновленное название события"
        assert updated_session.event.description == "Полностью новое описание события"
        assert updated_session.event.venue == "Первоначальное место"  # Не изменилось
        
        # Assert - проверяем field corrections
        assert len(updated_session.field_corrections) == 2
        corrections = {fc.field_name: fc for fc in updated_session.field_corrections}
        assert corrections["title"].corrected_value == "Обновленное название события"
        assert corrections["description"].corrected_value == "Полностью новое описание события"
    
    async def test_complete_publish_workflow(
        self,
        event_repository: EventRepositoryInterface,
        session_repository: SessionRepositoryInterface,
        analytics_repository: AnalyticsRepositoryInterface
    ):
        """Тест полного workflow публикации события."""
        # Arrange - создаем готовое к публикации событие
        admin_id, chat_id = 33333, -44444
        event = Event(
            title="Готовое к публикации событие",
            description="Полное описание события",
            start_datetime=datetime(2024, 12, 25, 18, 0, tzinfo=timezone.utc),
            venue="Концертный зал",
            address="Центр города",
            event_types={EventType.CONCERT},
            price="20 EUR"
        )
        
        session = Session(
            admin_id=admin_id,
            chat_id=chat_id,
            state=SessionState.PREVIEW,
            original_image_data=b"test_image_data"
        )
        session.set_event(event)
        await session_repository.save(session)
        
        # Mock services
        mock_telegram_service = AsyncMock()
        mock_telegram_service.publish_post.return_value = 12345  # message_id
        mock_telegram_service.delete_messages.return_value = None
        
        mock_post_formatter = Mock()
        mock_post_formatter.format_event_post.return_value = "Formatted post text"
        
        # Create handler
        handler = PublishEventHandler(
            session_repository=session_repository,
            event_repository=event_repository,
            analytics_repository=analytics_repository,
            telegram_service=mock_telegram_service,
            post_formatter_service=mock_post_formatter,
            channel_id="@test_channel"
        )
        
        # Act - публикуем событие
        command = PublishEventCommand(
            session_id=session.id,
            admin_id=admin_id
        )
        
        event_id = await handler.handle(command)
        
        # Assert - проверяем возвращенный event_id
        assert event_id is not None
        assert isinstance(event_id, str)
        
        # Assert - проверяем что событие сохранено в базу
        saved_event = await event_repository.get_by_id(event.id)
        assert saved_event is not None
        assert saved_event.title == "Готовое к публикации событие"
        
        # Assert - проверяем что сессия удалена
        cleared_session = await session_repository.get_by_id(session.id)
        assert cleared_session is None
        
        # Assert - проверяем вызовы сервисов
        mock_telegram_service.publish_post.assert_called_once()
        mock_post_formatter.format_event_post.assert_called_once()
        
        # Проверяем что правильное событие было передано в formatter
        formatter_call_args = mock_post_formatter.format_event_post.call_args[0][0]
        assert formatter_call_args.title == "Готовое к публикации событие"
        assert formatter_call_args.venue == "Концертный зал"


@pytest.mark.asyncio
class TestSessionStateWorkflow:
    """Тесты workflow управления состоянием сессии."""
    
    async def test_session_state_query_workflow(
        self,
        session_repository: SessionRepositoryInterface
    ):
        """Тест получения состояния сессии."""
        # Arrange - создаем сессию с полными данными
        admin_id, chat_id = 55555, -66666
        event = Event(
            title="Событие в сессии",
            description="Описание события",
            venue="Место проведения",
            start_datetime=datetime(2024, 12, 15, 19, 0, tzinfo=timezone.utc)
        )
        
        session = Session(
            admin_id=admin_id,
            chat_id=chat_id,
            state=SessionState.EDITING_FIELDS
        )
        session.set_event(event)
        session.add_bot_message("Проверьте данные события", 999)
        await session_repository.save(session)
        
        # Mock post formatter service
        mock_post_formatter = Mock()
        mock_post_formatter.format_event_post.return_value = "Formatted event preview"
        
        # Create handler
        handler = GetSessionStateHandler(
            session_repository=session_repository,
            post_formatter_service=mock_post_formatter
        )
        
        # Act - получаем состояние сессии
        query = GetSessionStateQuery(session_id=session.id, admin_id=admin_id)
        result = await handler.handle(query)
        
        # Assert
        assert result.session is not None
        assert result.session.admin_id == admin_id
        assert result.session.chat_id == chat_id
        assert result.session.state == SessionState.EDITING_FIELDS
        assert result.session.event is not None
        assert result.session.event.title == "Событие в сессии"
    
    async def test_session_state_transitions(
        self,
        session_repository: SessionRepositoryInterface
    ):
        """Тест переходов между состояниями сессии."""
        admin_id, chat_id = 77777, -88888
        
        # 1. Создаем начальную сессию
        initial_session = Session(
            admin_id=admin_id,
            chat_id=chat_id,
            state=SessionState.AWAITING_IMAGE
        )
        await session_repository.save(initial_session)
        
        # 2. Переходим к обработке изображения
        initial_session.transition_to(SessionState.PROCESSING_IMAGE)
        initial_session.original_image_data = b"image_data"
        await session_repository.save(initial_session)
        
        session = await session_repository.get_by_id(initial_session.id)
        assert session.state == SessionState.PROCESSING_IMAGE
        assert session.original_image_data == b"image_data"
        
        # 3. Переходим к отображению извлеченных данных
        session.transition_to(SessionState.DISPLAYING_EXTRACTED)
        session.set_event(Event(
            title="Новое событие",
            start_datetime=datetime(2024, 12, 15, 19, 0, tzinfo=timezone.utc)
        ))
        await session_repository.save(session)
        
        session = await session_repository.get_by_id(initial_session.id)
        assert session.state == SessionState.DISPLAYING_EXTRACTED
        assert session.event.title == "Новое событие"
        
        # 4. Переходим к предпросмотру
        session.transition_to(SessionState.PREVIEW)
        await session_repository.save(session)
        
        session = await session_repository.get_by_id(initial_session.id)
        assert session.state == SessionState.PREVIEW
        
        # 5. Публикуем и удаляем сессию
        session.transition_to(SessionState.PUBLISHED)
        await session_repository.delete(session.id)
        
        final_session = await session_repository.get_by_id(initial_session.id)
        assert final_session is None


@pytest.mark.asyncio  
class TestErrorHandlingWorkflows:
    """Тесты обработки ошибок в workflows."""
    
    async def test_extract_event_with_invalid_image(
        self,
        session_repository: SessionRepositoryInterface,
        analytics_repository: AnalyticsRepositoryInterface
    ):
        """Тест обработки ошибки при некорректном изображении."""
        # Arrange
        mock_llm_service = AsyncMock()
        mock_llm_service.extract_event_data.side_effect = Exception("Invalid image format")
        
        mock_telegram_service = AsyncMock()
        mock_telegram_service.check_admin_permissions.return_value = True
        mock_telegram_service.cancel_active_sessions.return_value = None
        
        handler = ExtractEventHandler(
            llm_service=mock_llm_service,
            session_repository=session_repository,
            analytics_repository=analytics_repository,
            telegram_service=mock_telegram_service,
            channel_id="@test_channel"
        )
        
        # Act & Assert - ожидаем исключение
        command = ExtractEventCommand(
            admin_id=11111,
            chat_id=-22222,
            image_data=b"invalid_image_data",
            message_id=100
        )
        
        with pytest.raises(Exception) as exc_info:
            await handler.handle(command)
        
        assert "Invalid image format" in str(exc_info.value)
    
    async def test_update_nonexistent_session(
        self,
        session_repository: SessionRepositoryInterface
    ):
        """Тест обновления несуществующей сессии."""
        # Arrange
        mock_telegram_service = AsyncMock()
        
        handler = UpdateEventFieldHandler(
            session_repository=session_repository,
            telegram_service=mock_telegram_service
        )
        
        # Act & Assert - ожидаем исключение ValueError
        command = UpdateEventFieldCommand(
            session_id="nonexistent_session_id",
            admin_id=99999,
            field_name="title",
            new_value="Новое название"
        )
        
        with pytest.raises(ValueError) as exc_info:
            await handler.handle(command)
            
        assert "сессия" in str(exc_info.value).lower() or "session" in str(exc_info.value).lower()