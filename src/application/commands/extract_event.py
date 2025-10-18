"""Command для извлечения данных мероприятия из изображения."""

from dataclasses import dataclass
from typing import Optional


@dataclass
class ExtractEventCommand:
    """Команда для извлечения данных мероприятия из изображения афиши."""
    
    admin_id: int                      # ID администратора Telegram
    chat_id: int                       # ID чата Telegram  
    image_data: bytes                  # Данные изображения
    message_id: Optional[int] = None   # ID сообщения с фото (для удаления)
    
    def __post_init__(self):
        """Валидация команды."""
        if not self.image_data:
            raise ValueError("Данные изображения не могут быть пустыми")
        
        if self.admin_id <= 0:
            raise ValueError("ID администратора должен быть положительным числом")
        
        if self.chat_id == 0:
            raise ValueError("ID чата не может быть равен 0")