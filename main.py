#!/usr/bin/env python3
"""
Leipzig Events Bot - Main entry point.

Telegram бот для извлечения данных о мероприятиях из афиш
с использованием LLM и публикации в Telegram канал.
"""

import asyncio
import logging
import os
import sys
from pathlib import Path

# Добавляем src в Python path
sys.path.insert(0, str(Path(__file__).parent / "src"))

from src.infrastructure.container import InfrastructureContainer, InfrastructureConfig
from src.presentation.telegram.bot import TelegramBot


# Настройка логирования
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler('logs/bot.log') if os.path.exists('logs') else logging.StreamHandler()
    ]
)

logger = logging.getLogger(__name__)


def load_config() -> InfrastructureConfig:
    """Загружает конфигурацию из environment variables."""
    
    # Обязательные переменные
    required_vars = [
        "TELEGRAM_BOT_TOKEN",
        "TELEGRAM_CHANNEL_ID",
        "DATABASE_URL",
        "REDIS_URL"
    ]
    
    missing_vars = []
    for var in required_vars:
        if not os.getenv(var):
            missing_vars.append(var)
    
    if missing_vars:
        logger.error(f"Missing required environment variables: {', '.join(missing_vars)}")
        logger.error("Please set all required variables in .env file or environment")
        sys.exit(1)
    
    # LLM конфигурация (хотя бы один ключ должен быть)
    claude_key = os.getenv("CLAUDE_API_KEY") or os.getenv("ANTHROPIC_API_KEY")
    openai_key = os.getenv("OPENAI_API_KEY")
    
    if not claude_key and not openai_key:
        logger.error("At least one LLM API key must be provided (CLAUDE_API_KEY or OPENAI_API_KEY)")
        sys.exit(1)
    
    return InfrastructureConfig(
        # Database
        database_url=os.getenv("DATABASE_URL"),
        redis_url=os.getenv("REDIS_URL"),
        
        # Telegram
        telegram_bot_token=os.getenv("TELEGRAM_BOT_TOKEN"),
        telegram_channel_id=os.getenv("TELEGRAM_CHANNEL_ID"),
        
        # LLM
        claude_api_key=claude_key,
        openai_api_key=openai_key,
        claude_model=os.getenv("CLAUDE_MODEL", "claude-3-haiku-20240307"),
        openai_model=os.getenv("OPENAI_MODEL", "gpt-4-vision-preview"),
        
        # Langfuse (optional)
        langfuse_secret_key=os.getenv("LANGFUSE_SECRET_KEY"),
        langfuse_public_key=os.getenv("LANGFUSE_PUBLIC_KEY"),
        langfuse_host=os.getenv("LANGFUSE_HOST"),
        
        # Other
        timezone=os.getenv("TIMEZONE", "Europe/Berlin"),
        database_echo=os.getenv("DATABASE_ECHO", "false").lower() == "true"
    )


async def setup_infrastructure(config: InfrastructureConfig) -> InfrastructureContainer:
    """Настраивает Infrastructure container."""
    
    logger.info("Initializing infrastructure...")
    
    container = InfrastructureContainer(config)
    await container.initialize()
    
    logger.info("Infrastructure initialized successfully")
    return container


async def main():
    """Главная функция приложения."""
    
    print("🚀 Starting Leipzig Events Bot...")
    logger.info("🚀 Starting Leipzig Events Bot...")
    
    try:
        # Загружаем .env файл перед конфигурацией
        try:
            from dotenv import load_dotenv
            if os.path.exists('.env'):
                load_dotenv()
                print("Loaded environment from .env file")
                logger.info("Loaded environment from .env file")
                # Проверка загрузки
                claude_key = os.getenv("CLAUDE_API_KEY")
                print(f"DEBUG: Claude key loaded: {'YES' if claude_key else 'NO'}")
                logger.info(f"DEBUG: Claude key loaded: {'YES' if claude_key else 'NO'}")
        except ImportError:
            print("python-dotenv not installed, using system environment")
            logger.info("python-dotenv not installed, using system environment")
        
        # Загружаем конфигурацию
        print("Loading configuration...")
        config = load_config()
        print("Configuration loaded successfully")
        logger.info("Configuration loaded successfully")
        
        # Отладочный вывод конфигурации (маскируем чувствительные данные)
        print("=== Configuration Debug ===")
        print(f"Database URL: {config.database_url}")
        print(f"Redis URL: {config.redis_url}")
        print(f"Telegram Bot Token: {'***' + config.telegram_bot_token[-10:] if config.telegram_bot_token else 'NOT SET'}")
        print(f"Telegram Channel: {config.telegram_channel_id}")
        print(f"Claude API Key: {'***' + config.claude_api_key[-10:] if config.claude_api_key else 'NOT SET'}")
        print(f"OpenAI API Key: {'***' + config.openai_api_key[-10:] if config.openai_api_key else 'NOT SET'}")
        print(f"Claude Model: {config.claude_model}")
        print(f"OpenAI Model: {config.openai_model}")
        print(f"Timezone: {config.timezone}")
        print("=== End Configuration ===")
        
        logger.info("=== Configuration Debug ===")
        logger.info(f"Database URL: {config.database_url}")
        logger.info(f"Redis URL: {config.redis_url}")
        logger.info(f"Telegram Bot Token: {'***' + config.telegram_bot_token[-10:] if config.telegram_bot_token else 'NOT SET'}")
        logger.info(f"Telegram Channel: {config.telegram_channel_id}")
        logger.info(f"Claude API Key: {'***' + config.claude_api_key[-10:] if config.claude_api_key else 'NOT SET'}")
        logger.info(f"OpenAI API Key: {'***' + config.openai_api_key[-10:] if config.openai_api_key else 'NOT SET'}")
        logger.info(f"Claude Model: {config.claude_model}")
        logger.info(f"OpenAI Model: {config.openai_model}")
        logger.info(f"Timezone: {config.timezone}")
        logger.info("=== End Configuration ===")
        
        
        # Настраиваем Infrastructure
        container = await setup_infrastructure(config)
        
        # Создаем и запускаем бота
        bot = TelegramBot(
            token=config.telegram_bot_token,
            container=container,
            channel_id=config.telegram_channel_id
        )
        
        logger.info(f"Bot configured for channel: {config.telegram_channel_id}")
        
        # Запускаем бота
        await bot.start()
        
        logger.info("✅ Bot started successfully! Press Ctrl+C to stop.")
        
        # Ждем сигнала завершения
        try:
            await asyncio.Event().wait()
        except KeyboardInterrupt:
            logger.info("Received shutdown signal...")
        
    except KeyboardInterrupt:
        logger.info("Shutdown requested by user")
    except Exception as e:
        logger.error(f"Critical error: {e}", exc_info=True)
        sys.exit(1)
    finally:
        # Очищаем ресурсы
        logger.info("Cleaning up resources...")
        
        if 'bot' in locals():
            await bot.stop()
        
        if 'container' in locals():
            await container.cleanup()
        
        logger.info("🛑 Bot stopped. Goodbye!")


if __name__ == "__main__":
    # Запускаем приложение (загрузка .env перенесена в main())
    asyncio.run(main())