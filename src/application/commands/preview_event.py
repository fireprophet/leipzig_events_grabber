"""Command для предпросмотра мероприятия."""

from dataclasses import dataclass


@dataclass
class PreviewEventCommand:
    """Команда для создания предпросмотра мероприятия перед публикацией."""
    
    session_id: str      # ID сессии
    admin_id: int        # ID администратора (для проверки прав)
    
    def __post_init__(self):
        """Валидация команды."""
        if not self.session_id.strip():
            raise ValueError("ID сессии не может быть пустым")
            
        if self.admin_id <= 0:
            raise ValueError("ID администратора должен быть положительным числом")