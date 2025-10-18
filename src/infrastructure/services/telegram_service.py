"""Telegram Bot API service implementation."""

import asyncio
from typing import List, Optional, Dict, Any
import aiohttp
import logging
from ...application.interfaces.services import TelegramServiceInterface
from ...domain.entities.event import Event

logger = logging.getLogger(__name__)


class TelegramService(TelegramServiceInterface):
    """Реализация сервиса Telegram Bot API."""
    
    def __init__(self, bot_token: str, base_url: str = "https://api.telegram.org"):
        self.bot_token = bot_token
        self.base_url = base_url
        self.api_url = f"{base_url}/bot{bot_token}"
    
    async def send_message(self, chat_id: int, text: str, parse_mode: str = "HTML", reply_markup: Optional[Dict] = None) -> int:
        """Отправляет сообщение в чат."""
        
        data = {
            "chat_id": chat_id,
            "text": text,
            "parse_mode": parse_mode
        }
        
        if reply_markup:
            data["reply_markup"] = reply_markup
        
        async with aiohttp.ClientSession() as session:
            async with session.post(f"{self.api_url}/sendMessage", json=data) as response:
                if response.status != 200:
                    error_text = await response.text()
                    logger.error(f"Failed to send message to {chat_id}: {error_text}")
                    raise Exception(f"Telegram API error: {response.status}")
                
                result = await response.json()
                return result["result"]["message_id"]
    
    async def edit_message(self, chat_id: int, message_id: int, text: str, parse_mode: str = "HTML", reply_markup: Optional[Dict] = None) -> None:
        """Редактирует существующее сообщение."""
        
        data = {
            "chat_id": chat_id,
            "message_id": message_id,
            "text": text,
            "parse_mode": parse_mode
        }
        
        if reply_markup:
            data["reply_markup"] = reply_markup
        
        async with aiohttp.ClientSession() as session:
            async with session.post(f"{self.api_url}/editMessageText", json=data) as response:
                if response.status != 200:
                    error_text = await response.text()
                    logger.error(f"Failed to edit message {message_id} in {chat_id}: {error_text}")
                    raise Exception(f"Telegram API error: {response.status}")
    
    async def delete_message(self, chat_id: int, message_id: int) -> None:
        """Удаляет сообщение."""
        
        data = {
            "chat_id": chat_id,
            "message_id": message_id
        }
        
        async with aiohttp.ClientSession() as session:
            async with session.post(f"{self.api_url}/deleteMessage", json=data) as response:
                if response.status != 200:
                    error_text = await response.text()
                    logger.warning(f"Failed to delete message {message_id} in {chat_id}: {error_text}")
                    # Не поднимаем исключение, так как сообщение может быть уже удалено
    
    async def delete_messages(self, chat_id: int, message_ids: List[int]) -> None:
        """Удаляет несколько сообщений."""
        
        # Telegram API позволяет удалять до 100 сообщений за раз
        for i in range(0, len(message_ids), 100):
            batch = message_ids[i:i+100]
            
            # Удаляем по одному, так как deleteMessages работает только для supergroups
            tasks = [self.delete_message(chat_id, msg_id) for msg_id in batch]
            await asyncio.gather(*tasks, return_exceptions=True)
    
    async def send_photo(self, chat_id: int, photo_data: bytes, caption: str = "", parse_mode: str = "HTML") -> int:
        """Отправляет фото в чат."""
        
        data = aiohttp.FormData()
        data.add_field('chat_id', str(chat_id))
        data.add_field('photo', photo_data, filename='photo.jpg', content_type='image/jpeg')
        data.add_field('caption', caption)
        data.add_field('parse_mode', parse_mode)
        
        async with aiohttp.ClientSession() as session:
            async with session.post(f"{self.api_url}/sendPhoto", data=data) as response:
                if response.status != 200:
                    error_text = await response.text()
                    logger.error(f"Failed to send photo to {chat_id}: {error_text}")
                    raise Exception(f"Telegram API error: {response.status}")
                
                result = await response.json()
                return result["result"]["message_id"]
    
    async def get_chat_administrators(self, chat_id: str) -> List[Dict[str, Any]]:
        """Получает список администраторов чата."""
        
        data = {"chat_id": chat_id}
        
        async with aiohttp.ClientSession() as session:
            async with session.post(f"{self.api_url}/getChatAdministrators", json=data) as response:
                if response.status != 200:
                    error_text = await response.text()
                    logger.error(f"Failed to get administrators for {chat_id}: {error_text}")
                    raise Exception(f"Telegram API error: {response.status}")
                
                result = await response.json()
                return result["result"]
    
    async def check_admin_permissions(self, user_id: int, channel_id: str) -> bool:
        """Проверяет права администратора в канале."""
        
        try:
            administrators = await self.get_chat_administrators(channel_id)
            admin_ids = [admin["user"]["id"] for admin in administrators]
            return user_id in admin_ids
        except Exception as e:
            logger.error(f"Failed to check admin permissions for user {user_id} in {channel_id}: {e}")
            return False
    
    async def get_chat_member(self, chat_id: str, user_id: int) -> Dict[str, Any]:
        """Получает информацию о участнике чата."""
        
        data = {
            "chat_id": chat_id,
            "user_id": user_id
        }
        
        async with aiohttp.ClientSession() as session:
            async with session.post(f"{self.api_url}/getChatMember", json=data) as response:
                if response.status != 200:
                    error_text = await response.text()
                    logger.error(f"Failed to get chat member {user_id} in {chat_id}: {error_text}")
                    raise Exception(f"Telegram API error: {response.status}")
                
                result = await response.json()
                return result["result"]
    
    async def publish_to_channel(self, channel_id: str, text: str, parse_mode: str = "HTML") -> int:
        """Публикует сообщение в канал."""
        
        data = {
            "chat_id": channel_id,
            "text": text,
            "parse_mode": parse_mode,
            "disable_web_page_preview": False
        }
        
        async with aiohttp.ClientSession() as session:
            async with session.post(f"{self.api_url}/sendMessage", json=data) as response:
                if response.status != 200:
                    error_text = await response.text()
                    logger.error(f"Failed to publish to channel {channel_id}: {error_text}")
                    raise Exception(f"Telegram API error: {response.status}")
                
                result = await response.json()
                return result["result"]["message_id"]
    
    async def create_inline_keyboard(self, buttons: List[List[Dict[str, str]]]) -> Dict[str, Any]:
        """Создает inline клавиатуру."""
        
        return {
            "inline_keyboard": buttons
        }
    
    async def answer_callback_query(self, callback_query_id: str, text: str = "", show_alert: bool = False) -> None:
        """Отвечает на callback query."""
        
        data = {
            "callback_query_id": callback_query_id,
            "text": text,
            "show_alert": show_alert
        }
        
        async with aiohttp.ClientSession() as session:
            async with session.post(f"{self.api_url}/answerCallbackQuery", json=data) as response:
                if response.status != 200:
                    error_text = await response.text()
                    logger.warning(f"Failed to answer callback query {callback_query_id}: {error_text}")
    
    async def get_file_url(self, file_id: str) -> str:
        """Получает URL для скачивания файла."""
        
        data = {"file_id": file_id}
        
        async with aiohttp.ClientSession() as session:
            async with session.post(f"{self.api_url}/getFile", json=data) as response:
                if response.status != 200:
                    error_text = await response.text()
                    logger.error(f"Failed to get file info for {file_id}: {error_text}")
                    raise Exception(f"Telegram API error: {response.status}")
                
                result = await response.json()
                file_path = result["result"]["file_path"]
                return f"{self.base_url}/file/bot{self.bot_token}/{file_path}"
    
    async def download_file(self, file_id: str) -> bytes:
        """Скачивает файл по file_id."""
        
        file_url = await self.get_file_url(file_id)
        
        async with aiohttp.ClientSession() as session:
            async with session.get(file_url) as response:
                if response.status != 200:
                    logger.error(f"Failed to download file from {file_url}")
                    raise Exception(f"HTTP error: {response.status}")
                
                return await response.read()
    
    async def publish_post(self, channel_id: str, text: str, image_data: Optional[bytes] = None) -> int:
        """Публикует пост в канал."""
        
        if image_data:
            # Публикуем с фото
            return await self.send_photo(
                chat_id=channel_id,
                photo_data=image_data,
                caption=text,
                parse_mode="HTML"
            )
        else:
            # Публикуем только текст
            return await self.publish_to_channel(
                channel_id=channel_id,
                text=text,
                parse_mode="HTML"
            )
    
    async def send_extraction_result(self, chat_id: int, session_id: str, event: Event) -> int:
        """Отправляет результат извлечения данных администратору для подтверждения."""
        
        # Формируем текст с данными события
        event_text = f"📝 <b>Извлеченные данные мероприятия</b>\n\n"
        event_text += f"🎭 <b>Название:</b> {event.title}\n"
        
        if event.venue:
            event_text += f"📍 <b>Место:</b> {event.venue}\n"
        
        if event.address:
            event_text += f"🏠 <b>Адрес:</b> {event.address}\n"
        
        if event.start_datetime:
            event_text += f"🗓 <b>Дата/время:</b> {event.start_datetime.strftime('%d.%m.%Y %H:%M')}\n"
        
        if event.end_datetime:
            event_text += f"🕐 <b>До:</b> {event.end_datetime.strftime('%d.%m.%Y %H:%M')}\n"
        
        if event.price:
            event_text += f"💰 <b>Цена:</b> {event.price}\n"
        elif event.is_free:
            event_text += f"💰 <b>Вход:</b> Бесплатно\n"
        
        if event.description:
            description = event.description[:150] + "..." if len(event.description) > 150 else event.description
            event_text += f"📝 <b>Описание:</b> {description}\n"
        
        if event.organizer_contact:
            event_text += f"📞 <b>Контакт:</b> {event.organizer_contact}\n"
        
        if event.event_types:
            types_str = ", ".join([str(t.value) for t in event.event_types])
            event_text += f"🏷 <b>Тип:</b> {types_str}\n"
        
        event_text += f"\n✏️ <i>Проверьте данные и отредактируйте при необходимости</i>"
        
        # Создаем inline клавиатуру для редактирования
        keyboard = {
            "inline_keyboard": [
                [
                    {"text": "✏️ Название", "callback_data": f"edit_title_{session_id}"},
                    {"text": "📍 Место", "callback_data": f"edit_venue_{session_id}"}
                ],
                [
                    {"text": "🗓 Начало", "callback_data": f"edit_start_datetime_{session_id}"},
                    {"text": "🕐 Окончание", "callback_data": f"edit_end_datetime_{session_id}"}
                ],
                [
                    {"text": "💰 Цена", "callback_data": f"edit_price_{session_id}"}
                ],
                [
                    {"text": "📝 Описание", "callback_data": f"edit_description_{session_id}"}
                ],
                [
                    {"text": "👁 Предпросмотр", "callback_data": f"preview_{session_id}"},
                    {"text": "✅ Опубликовать", "callback_data": f"publish_{session_id}"}
                ],
                [
                    {"text": "❌ Отменить", "callback_data": f"cancel_{session_id}"}
                ]
            ]
        }
        
        # Отправляем сообщение с inline кнопками
        return await self.send_message(
            chat_id=chat_id,
            text=event_text,
            parse_mode="HTML",
            reply_markup=keyboard
        )