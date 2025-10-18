"""Query для получения состояния сессии."""

from dataclasses import dataclass
from typing import Optional, Dict, List
from ...domain.entities.session import Session


@dataclass
class GetSessionStateQuery:
    """Запрос для получения текущего состояния сессии."""
    
    session_id: str      # ID сессии
    admin_id: int        # ID администратора (для проверки прав)
    
    def __post_init__(self):
        """Валидация запроса."""
        if not self.session_id.strip():
            raise ValueError("ID сессии не может быть пустым")
            
        if self.admin_id <= 0:
            raise ValueError("ID администратора должен быть положительным числом")


@dataclass
class SessionStateResponse:
    """Ответ с состоянием сессии."""
    
    session: Session                           # Объект сессии
    is_expired: bool                          # Истекла ли сессия
    editable_fields: Dict[str, str]           # Поля доступные для редактирования  
    missing_calendar_fields: List[str]        # Недостающие поля для календаря
    formatted_event_preview: Optional[str]    # Предпросмотр итогового поста