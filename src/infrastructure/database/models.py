"""Database models for SQLAlchemy."""

from sqlalchemy import Column, String, Integer, DateTime, Text, Boolean, JSON, Float
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.sql import func
import uuid

Base = declarative_base()


class EventModel(Base):
    """Модель опубликованного мероприятия."""
    
    __tablename__ = "events"
    
    # Основные поля
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    title = Column(String(500), nullable=False, index=True)
    venue = Column(String(300), nullable=False)
    address = Column(String(500))
    
    # Дата и время
    start_datetime = Column(DateTime(timezone=True), nullable=False, index=True)
    end_datetime = Column(DateTime(timezone=True))
    
    # Финансовая информация
    price = Column(String(100))
    is_free = Column(Boolean, default=False, index=True)
    
    # Контактная информация
    organizer_contact = Column(String(500))
    event_url = Column(String(1000))
    
    # Дополнительная информация
    description = Column(Text)
    age_restriction = Column(String(100))
    
    # Типы мероприятий (JSON массив)
    event_types = Column(JSON)
    
    # Метаданные
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    
    # Данные исходного изображения (для возможного повторного использования)
    original_image_path = Column(String(1000))  # Путь к сохраненному изображению
    
    def __repr__(self):
        return f"<Event(id={self.id}, title='{self.title}', venue='{self.venue}')>"


class CompletedSessionModel(Base):
    """Модель завершенной сессии для аналитики."""
    
    __tablename__ = "completed_sessions"
    
    # Основные поля
    id = Column(String(36), primary_key=True)  # UUID как строка
    admin_id = Column(Integer, nullable=False, index=True)
    chat_id = Column(Integer, nullable=False)
    
    # Результат сессии
    final_state = Column(String(50), nullable=False, index=True)
    event_id = Column(UUID(as_uuid=True), index=True)  # Связь с опубликованным мероприятием (если есть)
    
    # Временные метки
    created_at = Column(DateTime(timezone=True), nullable=False)
    completed_at = Column(DateTime(timezone=True), nullable=False)
    total_duration_seconds = Column(Float)
    
    # Статистика сессии
    message_count = Column(Integer, default=0)
    llm_extractions_count = Column(Integer, default=0)
    field_corrections_count = Column(Integer, default=0)
    retry_count = Column(Integer, default=0)
    
    # Детальные данные (JSON)
    message_history = Column(JSON)  # Полная история сообщений
    llm_extractions = Column(JSON)  # Данные всех вызовов LLM
    field_corrections = Column(JSON)  # Все корректировки полей администратором
    
    # Извлеченные данные
    final_event_data = Column(JSON)  # Финальные данные мероприятия
    corrected_fields = Column(JSON)  # Список исправленных полей
    
    def __repr__(self):
        return f"<CompletedSession(id={self.id}, admin_id={self.admin_id}, state='{self.final_state}')>"


class AdminActionModel(Base):
    """Модель действий администраторов для аудита."""
    
    __tablename__ = "admin_actions"
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    admin_id = Column(Integer, nullable=False, index=True)
    action_type = Column(String(100), nullable=False, index=True)  # "extract", "update_field", "publish", "cancel"
    session_id = Column(String(36), index=True)
    
    # Детали действия
    action_details = Column(JSON)
    
    # Метаданные
    timestamp = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    ip_address = Column(String(45))  # IPv6 поддержка
    
    def __repr__(self):
        return f"<AdminAction(id={self.id}, admin_id={self.admin_id}, action='{self.action_type}')>"


class LLMCallModel(Base):
    """Модель вызовов LLM для мониторинга и отладки."""
    
    __tablename__ = "llm_calls"
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    session_id = Column(String(36), index=True)
    
    # Параметры вызова
    model_name = Column(String(100), nullable=False, index=True)
    prompt_version = Column(String(50))
    
    # Результаты
    success = Column(Boolean, nullable=False, index=True)
    processing_time_seconds = Column(Float)
    tokens_used = Column(Integer)
    confidence_score = Column(Float)
    
    # Данные
    input_data = Column(JSON)  # Промпт и метаданные
    output_data = Column(JSON)  # Ответ LLM
    error_message = Column(Text)  # Ошибка, если была
    
    # Метаданные
    timestamp = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    
    def __repr__(self):
        return f"<LLMCall(id={self.id}, model='{self.model_name}', success={self.success})>"