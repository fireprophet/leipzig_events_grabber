"""Integration test configuration and fixtures."""

import pytest
import pytest_asyncio
import os
from typing import AsyncGenerator
from sqlalchemy import text

from src.infrastructure.container import InfrastructureContainer, InfrastructureConfig
from src.infrastructure.database.repositories import PostgreSQLEventRepository, RedisSessionRepository, PostgreSQLAnalyticsRepository


@pytest.fixture(scope="session")
def test_config() -> InfrastructureConfig:
    """Test configuration using environment variables."""
    return InfrastructureConfig(
        # Database - используем тестовые базы данных
        database_url=os.getenv("TEST_DATABASE_URL", "postgresql+asyncpg://user:password@localhost:5433/leipzig_events_test"),
        redis_url=os.getenv("TEST_REDIS_URL", "redis://localhost:6380/1"),  # DB 1 для тестов
        
        # Telegram (для интеграционных тестов не нужны реальные токены)
        telegram_bot_token="test_token",
        telegram_channel_id="@test_channel",
        
        # LLM (моки для тестов)
        claude_api_key=None,
        openai_api_key=None,
        
        # Other settings
        timezone="Europe/Berlin",
        database_echo=False
    )


@pytest_asyncio.fixture(scope="session")
async def infrastructure_container(test_config: InfrastructureConfig) -> AsyncGenerator[InfrastructureContainer, None]:
    """Infrastructure container for integration tests."""
    container = InfrastructureContainer(test_config)
    
    try:
        await container.initialize()
        # Создаем таблицы в тестовой базе
        await container._database_manager.create_tables()
        yield container
    finally:
        await container.cleanup()


@pytest_asyncio.fixture(scope="function")
async def clean_database(infrastructure_container: InfrastructureContainer):
    """Clean database before each test."""
    # Получаем database manager для очистки таблиц
    db_manager = infrastructure_container._database_manager
    
    if db_manager:
        async with db_manager.async_session_factory() as session:
            try:
                # Очищаем все таблицы в правильном порядке (учитывая foreign keys)
                await session.execute(text("DELETE FROM session_analytics"))
                await session.execute(text("DELETE FROM events")) 
                await session.commit()
            except Exception:
                # Таблицы могут не существовать при первом запуске
                await session.rollback()
    
    # Очищаем Redis
    try:
        redis_manager = infrastructure_container._redis_manager
        if redis_manager:
            redis_client = await redis_manager.get_redis()
            await redis_client.flushdb()
    except Exception:
        # Игнорируем ошибки Redis в тестах
        pass


@pytest_asyncio.fixture(scope="function")
async def db_session(infrastructure_container: InfrastructureContainer, clean_database):
    """Database session for repository tests."""
    db_manager = infrastructure_container._database_manager
    async with db_manager.async_session_factory() as session:
        yield session
        await session.commit()


@pytest_asyncio.fixture(scope="function")
async def event_repository(db_session):
    """Event repository for testing."""
    return PostgreSQLEventRepository(db_session)


@pytest_asyncio.fixture(scope="function") 
async def clean_redis(infrastructure_container: InfrastructureContainer):
    """Clean Redis before each test."""
    redis_manager = infrastructure_container._redis_manager
    redis_client = await redis_manager.get_redis()
    
    # Clean all keys
    await redis_client.flushdb()
    
    yield redis_client


@pytest_asyncio.fixture(scope="function")
async def session_repository(infrastructure_container: InfrastructureContainer, clean_database, clean_redis):
    """Session repository for testing."""
    return RedisSessionRepository(clean_redis)


@pytest_asyncio.fixture(scope="function")
async def analytics_repository(db_session):
    """Analytics repository for testing."""
    return PostgreSQLAnalyticsRepository(db_session)