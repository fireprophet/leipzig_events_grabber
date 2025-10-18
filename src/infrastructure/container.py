"""Dependency injection container for Infrastructure layer."""

import logging
from typing import Optional
from dataclasses import dataclass

from .database.connection import DatabaseManager, RedisManager
from .database.repositories import (
    PostgreSQLEventRepository,
    RedisSessionRepository,
    PostgreSQLAnalyticsRepository
)
from .services.telegram_service import TelegramService
from .services.llm_service import ClaudeLLMService, GPT4VisionLLMService, MultiLLMService
from .services.post_formatter import TelegramPostFormatter
from .services.calendar_service import CalendarService

from ..application.interfaces.repositories import (
    EventRepositoryInterface,
    SessionRepositoryInterface,
    AnalyticsRepositoryInterface
)
from ..application.interfaces.services import (
    TelegramServiceInterface,
    LLMServiceInterface,
    PostFormatterServiceInterface,
    CalendarServiceInterface
)

logger = logging.getLogger(__name__)


@dataclass
class InfrastructureConfig:
    """Конфигурация для Infrastructure layer."""
    
    # Database
    database_url: str
    redis_url: str
    
    # Telegram
    telegram_bot_token: str
    telegram_channel_id: str
    
    # LLM
    claude_api_key: Optional[str] = None
    openai_api_key: Optional[str] = None
    claude_model: str = "claude-3-haiku-20240307"
    openai_model: str = "gpt-4-vision-preview"
    
    # Langfuse
    langfuse_secret_key: Optional[str] = None
    langfuse_public_key: Optional[str] = None
    langfuse_host: Optional[str] = None
    
    # Other
    timezone: str = "Europe/Berlin"
    database_echo: bool = False


class InfrastructureContainer:
    """Container для всех Infrastructure зависимостей."""
    
    def __init__(self, config: InfrastructureConfig):
        self.config = config
        
        # Managers
        self._database_manager: Optional[DatabaseManager] = None
        self._redis_manager: Optional[RedisManager] = None
        
        # Repositories
        self._event_repository: Optional[EventRepositoryInterface] = None
        self._session_repository: Optional[SessionRepositoryInterface] = None
        self._analytics_repository: Optional[AnalyticsRepositoryInterface] = None
        
        # Services
        self._telegram_service: Optional[TelegramServiceInterface] = None
        self._llm_service: Optional[LLMServiceInterface] = None
        self._post_formatter_service: Optional[PostFormatterServiceInterface] = None
        self._calendar_service: Optional[CalendarServiceInterface] = None
    
    async def initialize(self) -> None:
        """Инициализирует все компоненты Infrastructure."""
        
        # Инициализируем database manager
        self._database_manager = DatabaseManager(
            self.config.database_url,
            echo=self.config.database_echo
        )
        await self._database_manager.create_tables()
        logger.info("Database manager initialized")
        
        # Инициализируем Redis manager
        self._redis_manager = RedisManager(self.config.redis_url)
        redis_client = await self._redis_manager.get_redis()
        await redis_client.ping()
        logger.info("Redis manager initialized")
        
        logger.info("Infrastructure container fully initialized")
    
    async def cleanup(self) -> None:
        """Очищает все ресурсы."""
        if self._database_manager:
            await self._database_manager.close()
        
        if self._redis_manager:
            await self._redis_manager.close()
        
        logger.info("Infrastructure container cleaned up")
    
    # Repository factories
    
    async def get_event_repository(self) -> EventRepositoryInterface:
        """Возвращает Event repository."""
        if self._event_repository is None:
            if not self._database_manager:
                raise RuntimeError("Database manager not initialized")
            
            # Создаем новую сессию для каждого использования
            async with self._database_manager.async_session_factory() as session:
                self._event_repository = PostgreSQLEventRepository(session)
        
        return self._event_repository
    
    async def get_session_repository(self) -> SessionRepositoryInterface:
        """Возвращает Session repository."""
        if self._session_repository is None:
            if not self._redis_manager:
                raise RuntimeError("Redis manager not initialized")
            
            redis_client = await self._redis_manager.get_redis()
            self._session_repository = RedisSessionRepository(redis_client)
        
        return self._session_repository
    
    async def get_analytics_repository(self) -> AnalyticsRepositoryInterface:
        """Возвращает Analytics repository."""
        if self._analytics_repository is None:
            if not self._database_manager:
                raise RuntimeError("Database manager not initialized")
            
            # Создаем новую сессию для каждого использования
            async with self._database_manager.async_session_factory() as session:
                self._analytics_repository = PostgreSQLAnalyticsRepository(session)
        
        return self._analytics_repository
    
    # Service factories
    
    def get_telegram_service(self) -> TelegramServiceInterface:
        """Возвращает Telegram service."""
        if self._telegram_service is None:
            self._telegram_service = TelegramService(
                bot_token=self.config.telegram_bot_token
            )
        
        return self._telegram_service
    
    def get_llm_service(self) -> LLMServiceInterface:
        """Возвращает LLM service с fallback."""
        if self._llm_service is None:
            primary_service = None
            fallback_service = None
            
            # Создаем primary service (Claude если есть ключ)
            if self.config.claude_api_key:
                primary_service = ClaudeLLMService(
                    api_key=self.config.claude_api_key,
                    model=self.config.claude_model,
                    langfuse_secret_key=self.config.langfuse_secret_key,
                    langfuse_public_key=self.config.langfuse_public_key,
                    langfuse_host=self.config.langfuse_host
                )
                logger.info("Claude LLM service configured as primary")
            
            # Создаем fallback service (OpenAI если есть ключ)
            if self.config.openai_api_key:
                fallback_service = GPT4VisionLLMService(
                    api_key=self.config.openai_api_key,
                    model=self.config.openai_model,
                    langfuse_secret_key=self.config.langfuse_secret_key,
                    langfuse_public_key=self.config.langfuse_public_key,
                    langfuse_host=self.config.langfuse_host
                )
                logger.info("GPT-4V LLM service configured as fallback")
                
                # Если нет Claude, используем OpenAI как primary
                if not primary_service:
                    primary_service = fallback_service
                    fallback_service = None
                    logger.info("GPT-4V LLM service configured as primary (no Claude key)")
            
            if not primary_service:
                raise ValueError("No LLM API key provided (Claude or OpenAI)")
            
            # Создаем MultiLLMService если есть fallback
            if fallback_service:
                self._llm_service = MultiLLMService(primary_service, fallback_service)
                logger.info("Multi-LLM service configured with fallback")
            else:
                self._llm_service = primary_service
                logger.info("Single LLM service configured")
        
        return self._llm_service
    
    def get_post_formatter_service(self) -> PostFormatterServiceInterface:
        """Возвращает Post formatter service."""
        if self._post_formatter_service is None:
            self._post_formatter_service = TelegramPostFormatter(
                timezone_name=self.config.timezone
            )
        
        return self._post_formatter_service
    
    def get_calendar_service(self) -> CalendarServiceInterface:
        """Возвращает Calendar service."""
        if self._calendar_service is None:
            self._calendar_service = CalendarService()
        
        return self._calendar_service
    
    # Convenience methods for getting session-scoped repositories
    
    async def get_event_repository_session(self):
        """Возвращает Event repository с новой database session."""
        if not self._database_manager:
            raise RuntimeError("Database manager not initialized")
        
        async with self._database_manager.async_session_factory() as session:
            yield PostgreSQLEventRepository(session)
            await session.commit()
    
    async def get_analytics_repository_session(self):
        """Возвращает Analytics repository с новой database session."""
        if not self._database_manager:
            raise RuntimeError("Database manager not initialized")
        
        async with self._database_manager.async_session_factory() as session:
            yield PostgreSQLAnalyticsRepository(session)
            await session.commit()


# Глобальный container (будет инициализирован в main)
infrastructure_container: Optional[InfrastructureContainer] = None


async def init_infrastructure(config: InfrastructureConfig) -> InfrastructureContainer:
    """Инициализирует Infrastructure container."""
    global infrastructure_container
    
    infrastructure_container = InfrastructureContainer(config)
    await infrastructure_container.initialize()
    
    logger.info("Infrastructure fully initialized")
    return infrastructure_container


async def cleanup_infrastructure():
    """Очищает Infrastructure container."""
    global infrastructure_container
    
    if infrastructure_container:
        await infrastructure_container.cleanup()
        infrastructure_container = None
    
    logger.info("Infrastructure cleaned up")


def get_container() -> InfrastructureContainer:
    """Возвращает глобальный Infrastructure container."""
    if infrastructure_container is None:
        raise RuntimeError("Infrastructure container not initialized")
    
    return infrastructure_container