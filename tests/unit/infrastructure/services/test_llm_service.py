"""Unit tests for LLM services."""

import pytest
import json
import base64
from unittest.mock import AsyncMock, Mock, patch
from datetime import datetime

from src.infrastructure.services.llm_service import (
    ClaudeLLMService,
    GPT4VisionLLMService, 
    MultiLLMService
)
from src.domain.entities.session import LLMExtraction


@pytest.mark.asyncio
class TestClaudeLLMService:
    """Тесты ClaudeLLMService."""
    
    def setup_method(self):
        """Настройка для каждого теста."""
        self.service = ClaudeLLMService(
            api_key="test_claude_key",
            model="claude-3-haiku-20240307"
        )
    
    async def test_extract_event_data_success(self):
        """Тест успешного извлечения данных через Claude."""
        # Arrange
        image_data = b"fake_image_data"
        mock_response = {
            "content": [{
                "text": '{"title": "Test Concert", "venue": "Test Hall", "start_datetime": "2024-03-15 19:30", "price": "25€", "event_types": ["концерт"]}'
            }],
            "usage": {
                "input_tokens": 100,
                "output_tokens": 50
            }
        }
        
        with patch('aiohttp.ClientSession.post') as mock_post:
            mock_post.return_value.__aenter__.return_value.status = 200
            mock_post.return_value.__aenter__.return_value.json = AsyncMock(return_value=mock_response)
            
            # Act
            result = await self.service.extract_event_data(image_data)
            
            # Assert
            assert result["title"] == "Test Concert"
            assert result["venue"] == "Test Hall"
            assert result["start_datetime"] == "2024-03-15 19:30"
            assert result["price"] == "25€"
            assert result["event_types"] == ["концерт"]
            
            # Проверяем вызов API
            mock_post.assert_called_once()
            call_args = mock_post.call_args
            assert call_args[0][0] == "https://api.anthropic.com/v1/messages"
            assert call_args[1]["headers"]["x-api-key"] == "test_claude_key"
    
    async def test_extract_event_data_with_langfuse(self):
        """Тест извлечения данных с Langfuse трейсингом."""
        # Arrange
        mock_langfuse = Mock()
        mock_trace = Mock()
        mock_span = Mock()
        mock_trace.span.return_value = mock_span
        mock_langfuse.trace.return_value = mock_trace
        
        service = ClaudeLLMService(
            api_key="test_key",
            langfuse_secret_key="test_secret",
            langfuse_public_key="test_public"
        )
        service.langfuse = mock_langfuse
        
        image_data = b"test_image"
        mock_response = {
            "content": [{"text": '{"title": "Event", "venue": "Venue"}'}],
            "usage": {"input_tokens": 50, "output_tokens": 25}
        }
        
        with patch('aiohttp.ClientSession.post') as mock_post:
            mock_post.return_value.__aenter__.return_value.status = 200
            mock_post.return_value.__aenter__.return_value.json = AsyncMock(return_value=mock_response)
            
            # Act
            result = await service.extract_event_data(image_data)
            
            # Assert
            assert result["title"] == "Event"
            mock_langfuse.trace.assert_called_once()
            mock_span.end.assert_called_once()
    
    async def test_extract_event_data_api_error(self):
        """Тест обработки ошибки Claude API."""
        # Arrange
        image_data = b"fake_image_data"
        
        with patch('aiohttp.ClientSession.post') as mock_post:
            mock_post.return_value.__aenter__.return_value.status = 400
            mock_post.return_value.__aenter__.return_value.text = AsyncMock(return_value="Bad Request")
            
            # Act & Assert
            with pytest.raises(Exception, match="Claude API error: 400"):
                await self.service.extract_event_data(image_data)
    
    async def test_extract_event_data_invalid_json(self):
        """Тест обработки невалидного JSON ответа."""
        # Arrange
        image_data = b"fake_image_data"
        mock_response = {
            "content": [{"text": "This is not JSON"}],
            "usage": {"input_tokens": 50, "output_tokens": 25}
        }
        
        with patch('aiohttp.ClientSession.post') as mock_post:
            mock_post.return_value.__aenter__.return_value.status = 200
            mock_post.return_value.__aenter__.return_value.json = AsyncMock(return_value=mock_response)
            
            # Act & Assert
            with pytest.raises(Exception, match="Invalid JSON response from Claude"):
                await self.service.extract_event_data(image_data)
    
    async def test_get_extraction_analytics(self):
        """Тест получения аналитических данных."""
        # Arrange
        image_data = b"test_image"
        extracted_data = {"title": "Test Event"}
        
        # Simulate previous extraction
        self.service._last_extraction_analytics = {
            "processing_time": 2.5,
            "tokens_used": 150,
            "raw_response": '{"title": "Test Event"}',
            "extracted_data": extracted_data
        }
        
        # Act
        analytics = await self.service.get_extraction_analytics(image_data, extracted_data)
        
        # Assert
        assert isinstance(analytics, LLMExtraction)
        assert analytics.model_name == "claude-3-haiku-20240307"
        assert analytics.processing_time_seconds == 2.5
        assert analytics.extracted_fields == extracted_data


@pytest.mark.asyncio
class TestGPT4VisionLLMService:
    """Тесты GPT4VisionLLMService."""
    
    def setup_method(self):
        """Настройка для каждого теста."""
        self.service = GPT4VisionLLMService(
            api_key="test_openai_key",
            model="gpt-4-vision-preview"
        )
    
    async def test_extract_event_data_success(self):
        """Тест успешного извлечения данных через GPT-4V."""
        # Arrange
        image_data = b"fake_image_data"
        mock_response = {
            "choices": [{
                "message": {
                    "content": '{"title": "GPT Event", "venue": "GPT Hall", "start_datetime": "2024-03-20 20:00"}'
                }
            }],
            "usage": {
                "prompt_tokens": 120,
                "completion_tokens": 80,
                "total_tokens": 200
            }
        }
        
        with patch('aiohttp.ClientSession.post') as mock_post:
            mock_post.return_value.__aenter__.return_value.status = 200
            mock_post.return_value.__aenter__.return_value.json = AsyncMock(return_value=mock_response)
            
            # Act
            result = await self.service.extract_event_data(image_data)
            
            # Assert
            assert result["title"] == "GPT Event"
            assert result["venue"] == "GPT Hall"
            assert result["start_datetime"] == "2024-03-20 20:00"
            
            # Проверяем вызов API
            mock_post.assert_called_once()
            call_args = mock_post.call_args
            assert call_args[0][0] == "https://api.openai.com/v1/chat/completions"
            assert "Bearer test_openai_key" in call_args[1]["headers"]["Authorization"]
    
    async def test_extract_event_data_with_langfuse_tracing(self):
        """Тест извлечения данных с Langfuse трейсингом."""
        # Arrange
        mock_langfuse = Mock()
        mock_trace = Mock()
        mock_span = Mock()
        mock_trace.span.return_value = mock_span
        mock_langfuse.trace.return_value = mock_trace
        
        service = GPT4VisionLLMService(
            api_key="test_key",
            langfuse_secret_key="test_secret",
            langfuse_public_key="test_public"
        )
        service.langfuse = mock_langfuse
        
        image_data = b"test_image"
        mock_response = {
            "choices": [{"message": {"content": '{"title": "Traced Event"}'}}],
            "usage": {"total_tokens": 100}
        }
        
        with patch('aiohttp.ClientSession.post') as mock_post:
            mock_post.return_value.__aenter__.return_value.status = 200
            mock_post.return_value.__aenter__.return_value.json = AsyncMock(return_value=mock_response)
            
            # Act
            result = await service.extract_event_data(image_data)
            
            # Assert
            assert result["title"] == "Traced Event"
            mock_langfuse.trace.assert_called_once()
            mock_span.end.assert_called_once()
    
    async def test_extract_event_data_openai_api_error(self):
        """Тест обработки ошибки OpenAI API."""
        # Arrange
        image_data = b"fake_image_data"
        
        with patch('aiohttp.ClientSession.post') as mock_post:
            mock_post.return_value.__aenter__.return_value.status = 401
            mock_post.return_value.__aenter__.return_value.text = AsyncMock(return_value="Unauthorized")
            
            # Act & Assert
            with pytest.raises(Exception, match="OpenAI API error: 401"):
                await self.service.extract_event_data(image_data)
    
    async def test_get_extraction_analytics_gpt4v(self):
        """Тест получения аналитических данных для GPT-4V."""
        # Arrange
        image_data = b"test_image"
        extracted_data = {"title": "GPT Event"}
        
        # Simulate previous extraction
        self.service._last_extraction_analytics = {
            "processing_time": 3.2,
            "tokens_used": 200,
            "raw_response": '{"title": "GPT Event"}',
            "extracted_data": extracted_data
        }
        
        # Act
        analytics = await self.service.get_extraction_analytics(image_data, extracted_data)
        
        # Assert
        assert isinstance(analytics, LLMExtraction)
        assert analytics.model_name == "gpt-4-vision-preview"
        assert analytics.processing_time_seconds == 3.2
        assert analytics.confidence_score is None  # GPT-4V не возвращает confidence


@pytest.mark.asyncio
class TestMultiLLMService:
    """Тесты MultiLLMService."""
    
    def setup_method(self):
        """Настройка для каждого теста."""
        self.primary_service = Mock()
        self.fallback_service = Mock()
        self.service = MultiLLMService(
            primary_service=self.primary_service,
            fallback_service=self.fallback_service
        )
    
    async def test_extract_event_data_primary_success(self):
        """Тест успешного извлечения с primary сервисом."""
        # Arrange
        image_data = b"test_image"
        expected_result = {"title": "Primary Event"}
        
        self.primary_service.extract_event_data = AsyncMock(return_value=expected_result)
        
        # Act
        result = await self.service.extract_event_data(image_data)
        
        # Assert
        assert result == expected_result
        self.primary_service.extract_event_data.assert_called_once_with(image_data)
        # Fallback не должен вызываться
        assert not hasattr(self.fallback_service, 'extract_event_data') or \
               not self.fallback_service.extract_event_data.called
    
    async def test_extract_event_data_fallback_on_primary_failure(self):
        """Тест fallback при ошибке primary сервиса."""
        # Arrange
        image_data = b"test_image"
        primary_error = Exception("Primary failed")
        fallback_result = {"title": "Fallback Event"}
        
        self.primary_service.extract_event_data = AsyncMock(side_effect=primary_error)
        self.fallback_service.extract_event_data = AsyncMock(return_value=fallback_result)
        
        # Act
        result = await self.service.extract_event_data(image_data)
        
        # Assert
        assert result == fallback_result
        self.primary_service.extract_event_data.assert_called_once_with(image_data)
        self.fallback_service.extract_event_data.assert_called_once_with(image_data)
    
    async def test_extract_event_data_both_services_fail(self):
        """Тест когда оба сервиса падают."""
        # Arrange
        image_data = b"test_image"
        primary_error = Exception("Primary failed")
        fallback_error = Exception("Fallback failed")
        
        self.primary_service.extract_event_data = AsyncMock(side_effect=primary_error)
        self.fallback_service.extract_event_data = AsyncMock(side_effect=fallback_error)
        
        # Act & Assert
        with pytest.raises(Exception, match="Both primary and fallback LLM services failed"):
            await self.service.extract_event_data(image_data)
        
        self.primary_service.extract_event_data.assert_called_once()
        self.fallback_service.extract_event_data.assert_called_once()
    
    async def test_extract_event_data_no_fallback_service(self):
        """Тест без fallback сервиса."""
        # Arrange
        service = MultiLLMService(primary_service=self.primary_service)
        image_data = b"test_image"
        primary_error = Exception("Primary failed")
        
        self.primary_service.extract_event_data = AsyncMock(side_effect=primary_error)
        
        # Act & Assert
        with pytest.raises(Exception, match="Primary failed"):
            await service.extract_event_data(image_data)
    
    async def test_extract_event_data_with_langfuse_tracing(self):
        """Тест трейсинга Langfuse в MultiLLMService."""
        # Arrange
        mock_langfuse = Mock()
        mock_trace = Mock()
        mock_primary_span = Mock()
        mock_trace.span.return_value = mock_primary_span
        mock_langfuse.trace.return_value = mock_trace
        
        self.service.langfuse = mock_langfuse
        
        image_data = b"test_image"
        expected_result = {"title": "Traced Event"}
        
        self.primary_service.extract_event_data = AsyncMock(return_value=expected_result)
        
        # Act
        result = await self.service.extract_event_data(image_data)
        
        # Assert
        assert result == expected_result
        mock_langfuse.trace.assert_called_once()
        mock_primary_span.end.assert_called_once()
    
    async def test_get_extraction_analytics_from_primary(self):
        """Тест получения аналитики от primary сервиса."""
        # Arrange
        image_data = b"test_image"
        extracted_data = {"title": "Test Event"}
        expected_analytics = LLMExtraction(
            timestamp=datetime.utcnow(),
            model_name="primary_model",
            prompt_version="v1.0",
            raw_response="{}",
            extracted_fields=extracted_data,
            processing_time_seconds=1.5
        )
        
        self.primary_service.get_extraction_analytics = AsyncMock(return_value=expected_analytics)
        
        # Act
        analytics = await self.service.get_extraction_analytics(image_data, extracted_data)
        
        # Assert
        assert analytics == expected_analytics
        self.primary_service.get_extraction_analytics.assert_called_once_with(image_data, extracted_data)
    
    async def test_get_extraction_analytics_fallback_on_primary_failure(self):
        """Тест получения аналитики от fallback при ошибке primary."""
        # Arrange
        image_data = b"test_image"
        extracted_data = {"title": "Test Event"}
        fallback_analytics = LLMExtraction(
            timestamp=datetime.utcnow(),
            model_name="fallback_model",
            prompt_version="v1.0",
            raw_response="{}",
            extracted_fields=extracted_data,
            processing_time_seconds=2.0
        )
        
        self.primary_service.get_extraction_analytics = AsyncMock(side_effect=Exception("Primary analytics failed"))
        self.fallback_service.get_extraction_analytics = AsyncMock(return_value=fallback_analytics)
        
        # Act
        analytics = await self.service.get_extraction_analytics(image_data, extracted_data)
        
        # Assert
        assert analytics == fallback_analytics
        self.fallback_service.get_extraction_analytics.assert_called_once_with(image_data, extracted_data)