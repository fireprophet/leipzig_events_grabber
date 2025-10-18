"""Unit tests for TelegramService."""

import pytest
from unittest.mock import AsyncMock, Mock, patch
import aiohttp
import json

from src.infrastructure.services.telegram_service import TelegramService


@pytest.mark.asyncio
class TestTelegramService:
    """Тесты TelegramService."""
    
    def setup_method(self):
        """Настройка для каждого теста."""
        self.service = TelegramService(bot_token="test_token")
    
    async def test_send_message_success(self):
        """Тест успешной отправки сообщения."""
        # Arrange
        mock_response = {
            "ok": True,
            "result": {
                "message_id": 123,
                "text": "Test message",
                "chat": {"id": 456}
            }
        }
        
        with patch('aiohttp.ClientSession.post') as mock_post:
            mock_post.return_value.__aenter__.return_value.status = 200
            mock_post.return_value.__aenter__.return_value.json = AsyncMock(return_value=mock_response)
            
            # Act
            message_id = await self.service.send_message(
                chat_id=456,
                text="Test message",
                parse_mode="HTML"
            )
            
            # Assert
            assert message_id == 123
            mock_post.assert_called_once()
            
            # Проверяем параметры запроса
            call_args = mock_post.call_args
            assert call_args[0][0] == "https://api.telegram.org/bottest_token/sendMessage"
            assert call_args[1]["json"]["chat_id"] == 456
            assert call_args[1]["json"]["text"] == "Test message"
            assert call_args[1]["json"]["parse_mode"] == "HTML"
    
    async def test_send_message_with_reply_markup(self):
        """Тест отправки сообщения с клавиатурой."""
        # Arrange
        mock_response = {
            "ok": True,
            "result": {"message_id": 123}
        }
        
        reply_markup = {
            "inline_keyboard": [[{"text": "Button", "callback_data": "test"}]]
        }
        
        with patch('aiohttp.ClientSession.post') as mock_post:
            mock_post.return_value.__aenter__.return_value.status = 200
            mock_post.return_value.__aenter__.return_value.json = AsyncMock(return_value=mock_response)
            
            # Act
            await self.service.send_message(
                chat_id=456,
                text="Test",
                reply_markup=reply_markup
            )
            
            # Assert
            call_args = mock_post.call_args
            assert call_args[1]["json"]["reply_markup"] == reply_markup
    
    async def test_send_message_api_error(self):
        """Тест обработки ошибки API."""
        # Arrange
        with patch('aiohttp.ClientSession.post') as mock_post:
            mock_post.return_value.__aenter__.return_value.status = 400
            mock_post.return_value.__aenter__.return_value.text = AsyncMock(return_value="Bad Request")
            
            # Act & Assert
            with pytest.raises(Exception, match="Telegram API error: 400"):
                await self.service.send_message(chat_id=456, text="Test")
    
    async def test_edit_message_success(self):
        """Тест успешного редактирования сообщения."""
        # Arrange
        mock_response = {"ok": True, "result": True}
        
        with patch('aiohttp.ClientSession.post') as mock_post:
            mock_post.return_value.__aenter__.return_value.status = 200
            mock_post.return_value.__aenter__.return_value.json = AsyncMock(return_value=mock_response)
            
            # Act
            await self.service.edit_message(
                chat_id=456,
                message_id=123,
                text="Edited message"
            )
            
            # Assert
            mock_post.assert_called_once()
            call_args = mock_post.call_args
            assert call_args[0][0] == "https://api.telegram.org/bottest_token/editMessageText"
            assert call_args[1]["json"]["message_id"] == 123
            assert call_args[1]["json"]["text"] == "Edited message"
    
    async def test_delete_message_success(self):
        """Тест успешного удаления сообщения."""
        # Arrange
        with patch('aiohttp.ClientSession.post') as mock_post:
            mock_post.return_value.__aenter__.return_value.status = 200
            
            # Act
            await self.service.delete_message(chat_id=456, message_id=123)
            
            # Assert
            mock_post.assert_called_once()
            call_args = mock_post.call_args
            assert call_args[0][0] == "https://api.telegram.org/bottest_token/deleteMessage"
            assert call_args[1]["json"]["message_id"] == 123
    
    async def test_delete_message_api_error_no_exception(self):
        """Тест что ошибки удаления сообщения не поднимают исключения."""
        # Arrange
        with patch('aiohttp.ClientSession.post') as mock_post:
            mock_post.return_value.__aenter__.return_value.status = 400
            mock_post.return_value.__aenter__.return_value.text = AsyncMock(return_value="Message not found")
            
            # Act - не должно поднимать исключение
            await self.service.delete_message(chat_id=456, message_id=123)
            
            # Assert
            mock_post.assert_called_once()
    
    async def test_delete_messages_batch(self):
        """Тест пакетного удаления сообщений."""
        # Arrange
        message_ids = [1, 2, 3, 4, 5]
        
        with patch.object(self.service, 'delete_message', new_callable=AsyncMock) as mock_delete:
            # Act
            await self.service.delete_messages(chat_id=456, message_ids=message_ids)
            
            # Assert
            assert mock_delete.call_count == 5
            for i, message_id in enumerate(message_ids):
                assert mock_delete.call_args_list[i][0] == (456, message_id)
    
    async def test_check_admin_permissions_true(self):
        """Тест проверки прав администратора - пользователь является админом."""
        # Arrange
        with patch.object(self.service, 'get_chat_administrators', new_callable=AsyncMock) as mock_get_admins:
            mock_get_admins.return_value = [
                {"user": {"id": 123}},
                {"user": {"id": 456}}
            ]
            
            # Act
            is_admin = await self.service.check_admin_permissions(123, "@test_channel")
            
            # Assert
            assert is_admin is True
            mock_get_admins.assert_called_once_with("@test_channel")
    
    async def test_check_admin_permissions_false(self):
        """Тест проверки прав администратора - пользователь не является админом."""
        # Arrange
        with patch.object(self.service, 'get_chat_administrators', new_callable=AsyncMock) as mock_get_admins:
            mock_get_admins.return_value = [
                {"user": {"id": 456}},
                {"user": {"id": 789}}
            ]
            
            # Act
            is_admin = await self.service.check_admin_permissions(123, "@test_channel")
            
            # Assert
            assert is_admin is False
    
    async def test_check_admin_permissions_api_error(self):
        """Тест проверки прав администратора при ошибке API."""
        # Arrange
        with patch.object(self.service, 'get_chat_administrators', new_callable=AsyncMock) as mock_get_admins:
            mock_get_admins.side_effect = Exception("API Error")
            
            # Act
            is_admin = await self.service.check_admin_permissions(123, "@test_channel")
            
            # Assert
            assert is_admin is False
    
    async def test_publish_to_channel_success(self):
        """Тест успешной публикации в канал."""
        # Arrange
        mock_response = {
            "ok": True,
            "result": {"message_id": 789}
        }
        
        with patch('aiohttp.ClientSession.post') as mock_post:
            mock_post.return_value.__aenter__.return_value.status = 200
            mock_post.return_value.__aenter__.return_value.json = AsyncMock(return_value=mock_response)
            
            # Act
            message_id = await self.service.publish_to_channel(
                channel_id="@test_channel",
                text="Published message"
            )
            
            # Assert
            assert message_id == 789
            call_args = mock_post.call_args
            assert call_args[1]["json"]["chat_id"] == "@test_channel"
            assert call_args[1]["json"]["disable_web_page_preview"] is False
    
    async def test_create_inline_keyboard(self):
        """Тест создания inline клавиатуры."""
        # Arrange
        buttons = [
            [{"text": "Button 1", "callback_data": "btn1"}],
            [{"text": "Button 2", "callback_data": "btn2"}]
        ]
        
        # Act
        keyboard = await self.service.create_inline_keyboard(buttons)
        
        # Assert
        assert keyboard == {"inline_keyboard": buttons}
    
    async def test_answer_callback_query(self):
        """Тест ответа на callback query."""
        # Arrange
        with patch('aiohttp.ClientSession.post') as mock_post:
            mock_post.return_value.__aenter__.return_value.status = 200
            
            # Act
            await self.service.answer_callback_query(
                callback_query_id="test_query_id",
                text="Answer text",
                show_alert=True
            )
            
            # Assert
            mock_post.assert_called_once()
            call_args = mock_post.call_args
            assert call_args[1]["json"]["callback_query_id"] == "test_query_id"
            assert call_args[1]["json"]["text"] == "Answer text"
            assert call_args[1]["json"]["show_alert"] is True
    
    async def test_download_file_success(self):
        """Тест скачивания файла."""
        # Arrange
        file_data = b"file_content"
        
        with patch.object(self.service, 'get_file_url', new_callable=AsyncMock) as mock_get_url:
            mock_get_url.return_value = "https://api.telegram.org/file/bottest_token/test.jpg"
            
            with patch('aiohttp.ClientSession.get') as mock_get:
                mock_get.return_value.__aenter__.return_value.status = 200
                mock_get.return_value.__aenter__.return_value.read = AsyncMock(return_value=file_data)
                
                # Act
                downloaded_data = await self.service.download_file("test_file_id")
                
                # Assert
                assert downloaded_data == file_data
                mock_get_url.assert_called_once_with("test_file_id")