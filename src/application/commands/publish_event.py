"""Command для публикации мероприятия."""

from dataclasses import dataclass


@dataclass
class PublishEventCommand:
    """Команда для публикации мероприятия в канал."""
    
    session_id: str      # ID сессии
    admin_id: int        # ID администратора (для проверки прав)
    
    def __post_init__(self):
        """Валидация команды."""
        if not self.session_id.strip():
            raise ValueError("ID сессии не может быть пустым")
            
        if self.admin_id <= 0:
            raise ValueError("ID администратора должен быть положительным числом")