"""Unit tests for Session entity."""

import pytest
from datetime import datetime, timedelta
from src.domain.entities.session import Session, SessionState, SessionMessage, LLMExtraction
from src.domain.entities.event import Event


class TestSession:
    """Тесты Session entity."""
    
    def test_create_new_session(self):
        """Тест создания новой сессии."""
        session = Session(admin_id=123, chat_id=456)
        
        assert session.id is not None
        assert session.admin_id == 123
        assert session.chat_id == 456
        assert session.state == SessionState.AWAITING_IMAGE
        assert len(session.message_history) == 0
        assert not session.is_expired()
    
    def test_session_expiration(self):
        """Тест истечения сессии."""
        session = Session()
        
        # Устанавливаем истечение в прошлом
        session.expires_at = datetime.utcnow() - timedelta(minutes=1)
        assert session.is_expired()
        
        # Продлеваем сессию
        session.extend_expiration(30)
        assert not session.is_expired()
    
    def test_state_transitions(self):
        """Тест переходов между состояниями."""
        session = Session()
        initial_message_count = len(session.message_history)
        
        session.transition_to(SessionState.PROCESSING_IMAGE)
        
        assert session.state == SessionState.PROCESSING_IMAGE
        assert len(session.message_history) > initial_message_count
        # Проверяем, что добавилось системное сообщение о переходе
        last_message = session.message_history[-1]
        assert "Переход из состояния" in last_message.content
    
    def test_add_messages(self):
        """Тест добавления различных типов сообщений."""
        session = Session()
        
        session.add_bot_message("Обрабатываю изображение...", 123)
        session.add_user_action("Загрузил изображение poster.jpg", 124)
        session.add_user_input("Исправленное название", 125)
        session.add_system_message("Сессия продлена")
        
        assert len(session.message_history) == 4
        
        # Проверяем типы сообщений
        messages = session.message_history
        assert messages[0].message_type == "bot_message"
        assert messages[1].message_type == "user_action"
        assert messages[2].message_type == "user_input"
        assert messages[3].message_type == "system_event"
        
        # Проверяем message_id
        assert messages[0].message_id == 123
        assert messages[3].message_id is None  # системные сообщения без ID
    
    def test_llm_extraction_tracking(self):
        """Тест отслеживания данных LLM."""
        session = Session()
        
        llm_data = LLMExtraction(
            timestamp=datetime.utcnow(),
            model_name="claude-3",
            prompt_version="v1.0",
            raw_response='{"title": "Концерт", "venue": "Hall"}',
            extracted_fields={"title": "Концерт", "venue": "Hall"},
            processing_time_seconds=2.5,
            confidence_score=0.9
        )
        
        session.add_llm_extraction(llm_data)
        
        assert len(session.llm_extractions) == 1
        assert session.llm_extractions[0].model_name == "claude-3"
        assert len(session.message_history) == 1
        assert "Извлечено полей: 2" in session.message_history[0].content
    
    def test_field_corrections_tracking(self):
        """Тест отслеживания корректировок полей."""
        session = Session()
        
        session.add_field_correction("title", "Old Title", "New Title")
        session.add_field_correction("venue", "Old Venue", "New Venue")
        
        assert len(session.field_corrections) == 2
        
        correction = session.field_corrections[0]
        assert correction.field_name == "title"
        assert correction.original_value == "Old Title"
        assert correction.corrected_value == "New Title"
        
        # Проверяем, что добавились сообщения о корректировках
        correction_messages = [msg for msg in session.message_history if msg.message_type == "field_correction"]
        assert len(correction_messages) == 2
    
    def test_retry_functionality(self):
        """Тест функциональности повторов."""
        session = Session()
        
        assert session.can_retry()
        assert session.retry_count == 0
        
        session.increment_retry_count()
        assert session.retry_count == 1
        assert session.can_retry()
        
        # Превышаем максимум попыток
        session.retry_count = 3
        assert not session.can_retry(max_retries=3)
    
    def test_message_ids_collection(self):
        """Тест сбора message_id для удаления."""
        session = Session()
        
        session.add_bot_message("Message 1", 101)
        session.add_bot_message("Message 2", 102)
        session.add_user_action("Action", 103)
        session.add_system_message("System event")  # без message_id
        
        message_ids = session.get_all_message_ids()
        
        assert len(message_ids) == 3
        assert 101 in message_ids
        assert 102 in message_ids
        assert 103 in message_ids
    
    def test_publishing_readiness(self):
        """Тест готовности к публикации."""
        session = Session()
        
        # Без мероприятия
        assert not session.is_ready_for_publishing()
        
        # С невалидным мероприятием
        event = Event()
        session.set_event(event)
        assert not session.is_ready_for_publishing()
        
        # С валидным мероприятием, но неправильное состояние
        event.title = "Концерт"
        event.start_datetime = datetime.utcnow()
        event.venue = "Hall"
        assert not session.is_ready_for_publishing()
        
        # Правильное состояние
        session.transition_to(SessionState.PREVIEW)
        assert session.is_ready_for_publishing()
    
    def test_analytics_summary(self):
        """Тест генерации сводки аналитики."""
        session = Session(admin_id=123)
        
        # Добавляем данные для аналитики
        session.add_field_correction("title", "Old", "New")
        session.increment_retry_count()
        session.set_event(Event(title="Test Event"))
        session.transition_to(SessionState.PUBLISHED)
        
        summary = session.get_analytics_summary()
        
        assert summary["admin_id"] == 123
        assert summary["final_state"] == "published"
        assert summary["field_corrections_count"] == 1
        assert summary["retry_count"] == 1
        assert summary["event_title"] == "Test Event"
        assert "corrected_fields" in summary
        assert "title" in summary["corrected_fields"]