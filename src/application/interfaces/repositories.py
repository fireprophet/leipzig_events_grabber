"""Repository interfaces для Application Layer."""

from abc import ABC, abstractmethod
from typing import Optional, List
from ...domain.entities.session import Session
from ...domain.entities.event import Event


class SessionRepositoryInterface(ABC):
    """Интерфейс для работы с сессиями (Redis)."""
    
    @abstractmethod
    async def save(self, session: Session) -> None:
        """Сохраняет сессию."""
        pass
    
    @abstractmethod
    async def get_by_id(self, session_id: str) -> Optional[Session]:
        """Получает сессию по ID."""
        pass
    
    @abstractmethod
    async def delete(self, session_id: str) -> None:
        """Удаляет сессию."""
        pass
    
    @abstractmethod
    async def get_by_admin_id(self, admin_id: int) -> List[Session]:
        """Получает все активные сессии администратора."""
        pass


class EventRepositoryInterface(ABC):
    """Интерфейс для работы с опубликованными мероприятиями (PostgreSQL)."""
    
    @abstractmethod
    async def save(self, event: Event) -> str:
        """Сохраняет мероприятие и возвращает его ID."""
        pass
    
    @abstractmethod
    async def get_by_id(self, event_id: str) -> Optional[Event]:
        """Получает мероприятие по ID."""
        pass
    
    @abstractmethod
    async def get_recent_events(self, limit: int = 50) -> List[Event]:
        """Получает список недавно опубликованных мероприятий."""
        pass


class AnalyticsRepositoryInterface(ABC):
    """Интерфейс для сохранения аналитических данных сессий."""
    
    @abstractmethod
    async def save_completed_session(self, session: Session) -> None:
        """Сохраняет завершенную сессию для аналитики."""
        pass