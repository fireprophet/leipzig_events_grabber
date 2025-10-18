"""Service interfaces для Application Layer."""

from abc import ABC, abstractmethod
from typing import Dict, Any, List, Optional
from ...domain.entities.session import LLMExtraction
from ...domain.entities.event import Event


class LLMServiceInterface(ABC):
    """Интерфейс для работы с LLM (Claude, GPT-4V и др.)."""
    
    @abstractmethod
    async def extract_event_data(self, image_data: bytes) -> Dict[str, Any]:
        """Извлекает данные мероприятия из изображения."""
        pass
    
    @abstractmethod
    async def get_extraction_analytics(self, image_data: bytes, extracted_data: Dict[str, Any]) -> LLMExtraction:
        """Возвращает данные извлечения для аналитики."""
        pass


class TelegramServiceInterface(ABC):
    """Интерфейс для работы с Telegram API."""
    
    @abstractmethod
    async def check_admin_permissions(self, user_id: int, chat_id: int) -> bool:
        """Проверяет, является ли пользователь администратором канала."""
        pass
    
    @abstractmethod
    async def send_message(self, chat_id: int, text: str, reply_markup=None) -> int:
        """Отправляет сообщение и возвращает message_id."""
        pass
    
    @abstractmethod
    async def edit_message(self, chat_id: int, message_id: int, text: str, reply_markup=None) -> None:
        """Редактирует существующее сообщение."""
        pass
    
    @abstractmethod
    async def delete_message(self, chat_id: int, message_id: int) -> None:
        """Удаляет сообщение."""
        pass
    
    @abstractmethod
    async def delete_messages(self, chat_id: int, message_ids: List[int]) -> None:
        """Удаляет множество сообщений."""
        pass
    
    @abstractmethod
    async def publish_post(self, channel_id: str, text: str, image_data: Optional[bytes] = None) -> int:
        """Публикует пост в канал."""
        pass
    
    @abstractmethod
    async def send_extraction_result(self, chat_id: int, session_id: str, event) -> int:
        """Отправляет результат извлечения данных администратору для подтверждения."""
        pass


class PostFormatterServiceInterface(ABC):
    """Интерфейс для форматирования постов."""
    
    @abstractmethod
    def format_event_post(self, event: Event) -> str:
        """Форматирует мероприятие в красивый пост для Telegram."""
        pass
    
    @abstractmethod
    def format_event_preview(self, event: Event) -> str:
        """Создает предпросмотр поста для подтверждения."""
        pass


class CalendarServiceInterface(ABC):
    """Интерфейс для работы с календарными интеграциями."""
    
    @abstractmethod
    def generate_google_calendar_url(self, event: Event) -> str:
        """Генерирует URL для добавления события в Google Calendar."""
        pass
    
    @abstractmethod
    def validate_calendar_data(self, event: Event) -> List[str]:
        """Проверяет данные события для календаря и возвращает недостающие поля."""
        pass