"""Database connection and session management."""

import asyncio
import logging
from typing import AsyncGenerator
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker
from sqlalchemy.pool import NullPool
import redis.asyncio as redis

from .models import Base

logger = logging.getLogger(__name__)


class DatabaseManager:
    """Менеджер подключений к базе данных."""
    
    def __init__(self, database_url: str, echo: bool = False):
        self.database_url = database_url
        self.echo = echo
        
        # Создаем async engine
        self.engine = create_async_engine(
            database_url,
            echo=echo,
            poolclass=NullPool  # Для async engine используем NullPool или AsyncAdaptedQueuePool
        )
        
        # Создаем session factory
        self.async_session_factory = async_sessionmaker(
            self.engine,
            class_=AsyncSession,
            expire_on_commit=False
        )
    
    async def create_tables(self):
        """Создает все таблицы в базе данных."""
        async with self.engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
            logger.info("Database tables created successfully")
    
    async def drop_tables(self):
        """Удаляет все таблицы из базы данных."""
        async with self.engine.begin() as conn:
            await conn.run_sync(Base.metadata.drop_all)
            logger.info("Database tables dropped successfully")
    
    async def get_session(self) -> AsyncGenerator[AsyncSession, None]:
        """Генератор для получения database session."""
        async with self.async_session_factory() as session:
            try:
                yield session
                await session.commit()
            except Exception:
                await session.rollback()
                raise
            finally:
                await session.close()
    
    async def close(self):
        """Закрывает все подключения к базе данных."""
        await self.engine.dispose()
        logger.info("Database connections closed")


class RedisManager:
    """Менеджер подключений к Redis."""
    
    def __init__(self, redis_url: str):
        self.redis_url = redis_url
        self._redis_pool = None
    
    async def get_redis(self) -> redis.Redis:
        """Получает Redis клиент."""
        if self._redis_pool is None:
            self._redis_pool = redis.ConnectionPool.from_url(
                self.redis_url,
                max_connections=20,
                decode_responses=False  # Нам нужны bytes для изображений
            )
        
        return redis.Redis(connection_pool=self._redis_pool)
    
    async def close(self):
        """Закрывает все подключения к Redis."""
        if self._redis_pool:
            await self._redis_pool.disconnect()
            logger.info("Redis connections closed")


# Глобальные экземпляры (будут инициализированы в main)
database_manager: DatabaseManager = None
redis_manager: RedisManager = None


async def init_database(database_url: str, echo: bool = False) -> DatabaseManager:
    """Инициализирует подключение к базе данных."""
    global database_manager
    
    database_manager = DatabaseManager(database_url, echo)
    await database_manager.create_tables()
    
    logger.info(f"Database initialized: {database_url}")
    return database_manager


async def init_redis(redis_url: str) -> RedisManager:
    """Инициализирует подключение к Redis."""
    global redis_manager
    
    redis_manager = RedisManager(redis_url)
    
    # Проверяем подключение
    redis_client = await redis_manager.get_redis()
    await redis_client.ping()
    
    logger.info(f"Redis initialized: {redis_url}")
    return redis_manager


async def close_connections():
    """Закрывает все подключения."""
    if database_manager:
        await database_manager.close()
    
    if redis_manager:
        await redis_manager.close()
    
    logger.info("All database connections closed")