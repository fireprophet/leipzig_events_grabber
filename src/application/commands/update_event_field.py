"""Command для обновления поля мероприятия."""

from dataclasses import dataclass
from typing import Any


@dataclass
class UpdateEventFieldCommand:
    """Команда для обновления конкретного поля мероприятия."""
    
    session_id: str      # ID сессии
    admin_id: int        # ID администратора (для проверки прав)
    field_name: str      # Название поля ('title', 'venue', 'price', etc.)
    new_value: Any       # Новое значение поля
    
    def __post_init__(self):
        """Валидация команды."""
        if not self.session_id.strip():
            raise ValueError("ID сессии не может быть пустым")
            
        if self.admin_id <= 0:
            raise ValueError("ID администратора должен быть положительным числом")
            
        if not self.field_name.strip():
            raise ValueError("Название поля не может быть пустым")
            
        # Проверяем допустимые поля
        allowed_fields = {
            'title', 'start_datetime', 'end_datetime', 'venue', 'address',
            'price', 'is_free', 'organizer_contact', 'event_url', 
            'description', 'age_restriction', 'event_types'
        }
        
        if self.field_name not in allowed_fields:
            raise ValueError(f"Недопустимое поле: {self.field_name}. "
                           f"Разрешенные поля: {', '.join(allowed_fields)}")