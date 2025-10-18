from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import Enum
from typing import Optional, Dict, Any, List
from uuid import UUID, uuid4

from .event import Event


class SessionState(Enum):
    """Состояния сессии диалога с администратором."""
    
    AWAITING_IMAGE = "awaiting_image"
    PROCESSING_IMAGE = "processing_image"
    DISPLAYING_EXTRACTED = "displaying_extracted"
    EDITING_FIELDS = "editing_fields"
    PREVIEW = "preview"
    PUBLISHED = "published"
    CANCELLED = "cancelled"
    EXPIRED = "expired"


@dataclass
class SessionMessage:
    """Отдельное сообщение в рамках сессии."""
    
    timestamp: datetime
    message_type: str  # "user_action", "bot_message", "llm_extraction", "user_input", "system_event"
    content: str
    message_id: Optional[int] = None
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class FieldCorrection:
    """Информация о корректировке поля администратором."""
    
    field_name: str
    original_value: Any
    corrected_value: Any
    timestamp: datetime
    
    
@dataclass
class LLMExtraction:
    """Данные извлечения LLM для аналитики."""
    
    timestamp: datetime
    model_name: str  # "claude-3", "gpt-4v"
    prompt_version: str
    raw_response: str
    extracted_fields: Dict[str, Any]
    processing_time_seconds: float
    confidence_score: Optional[float] = None


@dataclass
class Session:
    """
    Domain entity для сессии взаимодействия с администратором.
    Отслеживает состояние диалога, полную историю и данные для аналитики.
    """
    
    id: str = field(default_factory=lambda: str(uuid4()))
    admin_id: int = 0
    chat_id: int = 0
    state: SessionState = SessionState.AWAITING_IMAGE
    
    # Данные мероприятия
    event: Optional[Event] = None
    original_image_data: Optional[bytes] = None
    
    # Состояние диалога
    current_editing_field: Optional[str] = None
    retry_count: int = 0
    
    # Полная история сообщений для UI и аналитики
    message_history: List[SessionMessage] = field(default_factory=list)
    
    # Данные для аналитики
    llm_extractions: List[LLMExtraction] = field(default_factory=list)
    field_corrections: List[FieldCorrection] = field(default_factory=list)
    
    # Временные метки
    created_at: datetime = field(default_factory=datetime.utcnow)
    updated_at: datetime = field(default_factory=datetime.utcnow)
    completed_at: Optional[datetime] = None
    expires_at: datetime = field(default_factory=lambda: datetime.utcnow() + timedelta(minutes=30))
    
    def is_expired(self) -> bool:
        """Проверяет, истекла ли сессия."""
        return datetime.utcnow() > self.expires_at
    
    def extend_expiration(self, minutes: int = 30) -> None:
        """Продлевает время жизни сессии."""
        self.expires_at = datetime.utcnow() + timedelta(minutes=minutes)
        self.updated_at = datetime.utcnow()
    
    def transition_to(self, new_state: SessionState) -> None:
        """Переводит сессию в новое состояние."""
        old_state = self.state
        self.state = new_state
        self.updated_at = datetime.utcnow()
        
        # Записываем системное событие
        self.add_system_message(f"Переход из состояния {old_state.value} в {new_state.value}")
        
        # Автоматическое продление при активности
        if new_state not in [SessionState.PUBLISHED, SessionState.CANCELLED, SessionState.EXPIRED]:
            self.extend_expiration()
        else:
            self.completed_at = datetime.utcnow()
    
    def set_event(self, event: Event) -> None:
        """Устанавливает данные мероприятия."""
        self.event = event
        self.updated_at = datetime.utcnow()
    
    def add_message(self, message_type: str, content: str, message_id: Optional[int] = None, metadata: Dict = None) -> None:
        """Добавляет сообщение в историю."""
        message = SessionMessage(
            timestamp=datetime.utcnow(),
            message_type=message_type,
            content=content,
            message_id=message_id,
            metadata=metadata or {}
        )
        self.message_history.append(message)
        self.updated_at = datetime.utcnow()
    
    def add_user_action(self, action: str, message_id: Optional[int] = None) -> None:
        """Добавляет действие пользователя."""
        self.add_message("user_action", action, message_id)
    
    def add_bot_message(self, message: str, message_id: int) -> None:
        """Добавляет сообщение бота."""
        self.add_message("bot_message", message, message_id)
    
    def add_user_input(self, input_text: str, message_id: Optional[int] = None) -> None:
        """Добавляет пользовательский ввод."""
        self.add_message("user_input", input_text, message_id)
    
    def add_system_message(self, event: str) -> None:
        """Добавляет системное событие."""
        self.add_message("system_event", event)
    
    def add_llm_extraction(self, llm_data: LLMExtraction) -> None:
        """Добавляет данные извлечения LLM для аналитики."""
        self.llm_extractions.append(llm_data)
        self.add_message(
            "llm_extraction", 
            f"Извлечено полей: {len(llm_data.extracted_fields)}, время: {llm_data.processing_time_seconds:.2f}с",
            metadata={
                "model": llm_data.model_name,
                "fields_count": len(llm_data.extracted_fields),
                "processing_time": llm_data.processing_time_seconds
            }
        )
        self.updated_at = datetime.utcnow()
    
    def add_field_correction(self, field_name: str, original_value: Any, corrected_value: Any) -> None:
        """Записывает корректировку поля администратором."""
        correction = FieldCorrection(
            field_name=field_name,
            original_value=original_value,
            corrected_value=corrected_value,
            timestamp=datetime.utcnow()
        )
        self.field_corrections.append(correction)
        self.add_message(
            "field_correction",
            f"Исправлено поле '{field_name}': '{original_value}' → '{corrected_value}'",
            metadata={
                "field_name": field_name,
                "original": str(original_value),
                "corrected": str(corrected_value)
            }
        )
        self.updated_at = datetime.utcnow()
    
    def get_all_message_ids(self) -> List[int]:
        """Возвращает все message_id для удаления при завершении сессии."""
        return [msg.message_id for msg in self.message_history if msg.message_id is not None]
    
    def increment_retry_count(self) -> None:
        """Увеличивает счетчик повторных попыток."""
        self.retry_count += 1
        self.add_system_message(f"Повторная попытка #{self.retry_count}")
        self.updated_at = datetime.utcnow()
    
    def can_retry(self, max_retries: int = 3) -> bool:
        """Проверяет, можно ли повторить операцию."""
        return self.retry_count < max_retries
    
    def is_ready_for_publishing(self) -> bool:
        """Проверяет готовность сессии к публикации."""
        return (
            self.event is not None and 
            self.event.is_valid_basic() and
            self.state == SessionState.PREVIEW
        )
    
    def get_analytics_summary(self) -> Dict[str, Any]:
        """Возвращает сводку для аналитики."""
        total_time = None
        if self.completed_at:
            total_time = (self.completed_at - self.created_at).total_seconds()
        
        return {
            "session_id": self.id,
            "admin_id": self.admin_id,
            "final_state": self.state.value,
            "total_time_seconds": total_time,
            "message_count": len(self.message_history),
            "llm_extractions_count": len(self.llm_extractions),
            "field_corrections_count": len(self.field_corrections),
            "retry_count": self.retry_count,
            "corrected_fields": [fc.field_name for fc in self.field_corrections],
            "event_title": self.event.title if self.event else None
        }
    
    def get_session_summary(self) -> str:
        """Возвращает краткую сводку сессии для логирования."""
        event_title = self.event.title if self.event else "Без названия"
        return f"Session {self.id[:8]}, Admin {self.admin_id}, State {self.state.value}, Event: {event_title}"