"""Integration tests for SessionRepository with Redis."""

import pytest
from datetime import datetime, timezone
from uuid import uuid4

from src.domain.entities.session import Session, SessionState, LLMExtraction, FieldCorrection
from src.domain.entities.event import Event
from src.domain.value_objects.event_type import EventType
from src.application.interfaces.repositories import SessionRepositoryInterface


@pytest.mark.asyncio
class TestSessionRepositoryIntegration:
    """Интеграционные тесты для SessionRepository с реальной Redis."""
    
    async def test_save_and_get_session(self, session_repository: SessionRepositoryInterface):
        """Тест сохранения и получения сессии."""
        # Arrange
        session = Session(
            admin_id=12345,
            chat_id=-67890,
            state=SessionState.DISPLAYING_EXTRACTED
        )
        session.add_user_action("Загрузил изображение события", message_id=100)
        
        # Act - сохраняем сессию
        await session_repository.save(session)
        
        # Act - получаем сессию по ID
        retrieved_session = await session_repository.get_by_id(session.id)
        
        # Assert
        assert retrieved_session is not None
        assert retrieved_session.admin_id == 12345
        assert retrieved_session.chat_id == -67890
        assert retrieved_session.state == SessionState.DISPLAYING_EXTRACTED
        assert len(retrieved_session.message_history) == 1  # only user_action
    
    async def test_get_nonexistent_session(self, session_repository: SessionRepositoryInterface):
        """Тест получения несуществующей сессии."""
        # Arrange
        nonexistent_id = str(uuid4())
        
        # Act
        result = await session_repository.get_by_id(nonexistent_id)
        
        # Assert
        assert result is None
    
    async def test_delete_session(self, session_repository: SessionRepositoryInterface):
        """Тест удаления сессии."""
        # Arrange
        session = Session(
            admin_id=11111,
            chat_id=-22222,
            state=SessionState.PREVIEW
        )
        await session_repository.save(session)
        
        # Проверяем что сессия существует
        assert await session_repository.get_by_id(session.id) is not None
        
        # Act - удаляем сессию
        await session_repository.delete(session.id)
        
        # Assert - сессии больше нет
        assert await session_repository.get_by_id(session.id) is None
    
    async def test_session_with_event(self, session_repository: SessionRepositoryInterface):
        """Тест сохранения сессии с событием."""
        # Arrange
        event = Event(
            title="Тестовое событие",
            description="Описание тестового события",
            venue="Тестовое место",
            start_datetime=datetime(2024, 12, 15, 19, 0, tzinfo=timezone.utc),
            event_types={EventType.CONCERT}
        )
        
        session = Session(
            admin_id=33333,
            chat_id=-44444,
            state=SessionState.EDITING_FIELDS
        )
        session.set_event(event)
        
        # Act
        await session_repository.save(session)
        retrieved_session = await session_repository.get_by_id(session.id)
        
        # Assert
        assert retrieved_session is not None
        assert retrieved_session.event is not None
        assert retrieved_session.event.title == "Тестовое событие"
        assert retrieved_session.event.description == "Описание тестового события"
        assert retrieved_session.event.venue == "Тестовое место"
        assert retrieved_session.event.event_types == {EventType.CONCERT}
    
    async def test_session_with_llm_extraction(self, session_repository: SessionRepositoryInterface):
        """Тест сохранения сессии с данными LLM извлечения."""
        # Arrange
        llm_extraction = LLMExtraction(
            timestamp=datetime.now(timezone.utc),
            model_name="claude-3-haiku",
            prompt_version="v1.2",
            raw_response="Extracted event data...",
            extracted_fields={"title": "Концерт", "venue": "Оперный театр"},
            processing_time_seconds=2.5,
            confidence_score=0.92
        )
        
        session = Session(
            admin_id=55555,
            chat_id=-66666,
            state=SessionState.EDITING_FIELDS
        )
        session.add_llm_extraction(llm_extraction)
        
        # Act
        await session_repository.save(session)
        retrieved_session = await session_repository.get_by_id(session.id)
        
        # Assert
        assert retrieved_session is not None
        assert len(retrieved_session.llm_extractions) == 1
        llm_data = retrieved_session.llm_extractions[0]
        assert llm_data.model_name == "claude-3-haiku"
        assert llm_data.prompt_version == "v1.2"
        assert llm_data.processing_time_seconds == 2.5
        assert llm_data.confidence_score == 0.92
        assert llm_data.extracted_fields == {"title": "Концерт", "venue": "Оперный театр"}
    
    async def test_session_with_image_data(self, session_repository: SessionRepositoryInterface):
        """Тест сохранения сессии с данными изображения."""
        # Arrange
        image_data = b"fake_image_bytes_12345"
        
        session = Session(
            admin_id=77777,
            chat_id=-88888,
            state=SessionState.PROCESSING_IMAGE,
            original_image_data=image_data
        )
        
        # Act
        await session_repository.save(session)
        retrieved_session = await session_repository.get_by_id(session.id)
        
        # Assert
        assert retrieved_session is not None
        assert retrieved_session.original_image_data == image_data
    
    async def test_update_session_state(self, session_repository: SessionRepositoryInterface):
        """Тест обновления состояния сессии."""
        # Arrange
        session = Session(
            admin_id=10001,
            chat_id=-10002,
            state=SessionState.PROCESSING_IMAGE
        )
        await session_repository.save(session)
        
        # Act - изменяем состояние и добавляем сообщение
        session.transition_to(SessionState.EDITING_FIELDS)
        session.add_bot_message("Пожалуйста, проверьте извлеченные данные", 200)
        await session_repository.save(session)
        
        # Assert
        updated_session = await session_repository.get_by_id(session.id)
        assert updated_session is not None
        assert updated_session.state == SessionState.EDITING_FIELDS
        # Проверяем что история сообщений сохранилась
        bot_messages = [msg for msg in updated_session.message_history if msg.message_type == "bot_message"]
        assert len(bot_messages) == 1
        assert bot_messages[0].message_id == 200
    
    async def test_multiple_sessions_different_users(self, session_repository: SessionRepositoryInterface):
        """Тест работы с множественными сессиями разных пользователей."""
        # Arrange
        sessions = [
            Session(admin_id=i, chat_id=-(i+1000), state=SessionState.AWAITING_IMAGE)
            for i in range(1, 6)
        ]
        
        # Act - сохраняем все сессии
        for session in sessions:
            await session_repository.save(session)
        
        # Assert - проверяем что все сохранились независимо
        for session in sessions:
            retrieved = await session_repository.get_by_id(session.id)
            assert retrieved is not None
            assert retrieved.admin_id == session.admin_id
            assert retrieved.chat_id == session.chat_id
            assert retrieved.state == SessionState.AWAITING_IMAGE
    
    async def test_session_with_complex_event_data(self, session_repository: SessionRepositoryInterface):
        """Тест сохранения сессии со сложным событием."""
        # Arrange
        event = Event(
            title="Комплексное событие с эмодзи 🎭",
            description="Очень длинное описание " * 50,  # Большое описание
            start_datetime=datetime(2024, 12, 25, 20, 0, tzinfo=timezone.utc),
            end_datetime=datetime(2024, 12, 25, 23, 30, tzinfo=timezone.utc),
            venue="Очень длинное название места проведения с символами äöüß",
            address="Длинный адрес с номером дома 123/456 и спецсимволами @#$",
            event_types={EventType.THEATER, EventType.ART, EventType.FESTIVAL},
            price="Free / 10-50 EUR",
            is_free=False,
            organizer_contact="very.long.email@example-domain.com",
            event_url="https://very-long-url.example.com/events/complex-event-with-many-parameters"
        )
        
        session = Session(
            admin_id=20001,
            chat_id=-30002,
            state=SessionState.PREVIEW,
            original_image_data=b"large_image_data" * 100  # Большие данные изображения
        )
        session.set_event(event)
        session.add_bot_message("Предпросмотр готов", 500)
        
        # Act
        await session_repository.save(session)
        retrieved_session = await session_repository.get_by_id(session.id)
        
        # Assert
        assert retrieved_session is not None
        assert retrieved_session.event.title == event.title
        assert retrieved_session.event.description == event.description
        assert retrieved_session.event.event_types == event.event_types
        assert retrieved_session.event.price == event.price
        assert retrieved_session.original_image_data == session.original_image_data
    
    async def test_session_with_field_corrections(self, session_repository: SessionRepositoryInterface):
        """Тест сохранения сессии с корректировками полей."""
        # Arrange
        session = Session(
            admin_id=40001,
            chat_id=-40002,
            state=SessionState.EDITING_FIELDS
        )
        
        # Добавляем несколько корректировок
        session.add_field_correction("title", "Старое название", "Новое название")
        session.add_field_correction("venue", "Старое место", "Новое место")
        session.current_editing_field = "price"
        session.increment_retry_count()
        
        # Act
        await session_repository.save(session)
        retrieved_session = await session_repository.get_by_id(session.id)
        
        # Assert
        assert retrieved_session is not None
        assert len(retrieved_session.field_corrections) == 2
        assert retrieved_session.current_editing_field == "price"
        assert retrieved_session.retry_count == 1
        
        # Проверяем корректировки
        corrections = retrieved_session.field_corrections
        assert corrections[0].field_name == "title"
        assert corrections[0].original_value == "Старое название"
        assert corrections[0].corrected_value == "Новое название"
        assert corrections[1].field_name == "venue"
        
    async def test_get_sessions_by_admin_id(self, session_repository: SessionRepositoryInterface):
        """Тест получения всех сессий администратора."""
        # Arrange
        admin_id = 50001
        sessions = [
            Session(admin_id=admin_id, chat_id=-50001, state=SessionState.AWAITING_IMAGE),
            Session(admin_id=admin_id, chat_id=-50002, state=SessionState.EDITING_FIELDS),
            Session(admin_id=99999, chat_id=-99999, state=SessionState.PREVIEW)  # Другой админ
        ]
        
        # Act - сохраняем все сессии
        for session in sessions:
            await session_repository.save(session)
        
        # Act - получаем сессии конкретного администратора
        admin_sessions = await session_repository.get_by_admin_id(admin_id)
        
        # Assert
        assert len(admin_sessions) == 2
        for session in admin_sessions:
            assert session.admin_id == admin_id
        
        # Проверяем что сессия другого админа не попала в результат
        admin_ids = [s.admin_id for s in admin_sessions]
        assert 99999 not in admin_ids