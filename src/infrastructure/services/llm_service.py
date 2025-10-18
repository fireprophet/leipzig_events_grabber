"""LLM service implementation for event data extraction with Langfuse tracing."""

import asyncio
import base64
import json
import logging
import time
from typing import Dict, Any, Optional
import aiohttp
from datetime import datetime

try:
    from langfuse import Langfuse
    from langfuse.decorators import observe
    LANGFUSE_AVAILABLE = True
except ImportError:
    LANGFUSE_AVAILABLE = False
    logging.warning("Langfuse not available. Install with: pip install langfuse")

from ...application.interfaces.services import LLMServiceInterface
from ...domain.entities.session import LLMExtraction

logger = logging.getLogger(__name__)


class ClaudeLLMService(LLMServiceInterface):
    """Claude API implementation с Langfuse трейсингом."""
    
    def __init__(self, api_key: str, model: str = "claude-3-haiku-20240307", langfuse_secret_key: Optional[str] = None, langfuse_public_key: Optional[str] = None, langfuse_host: Optional[str] = None):
        self.api_key = api_key
        self.model = model
        self.base_url = "https://api.anthropic.com/v1/messages"
        self.prompt_version = "v1.0"
        
        # Инициализация Langfuse
        self.langfuse = None
        if LANGFUSE_AVAILABLE and langfuse_secret_key and langfuse_public_key:
            self.langfuse = Langfuse(
                secret_key=langfuse_secret_key,
                public_key=langfuse_public_key,
                host=langfuse_host or "https://cloud.langfuse.com"
            )
            logger.info("Langfuse initialized for Claude LLM service")
        else:
            logger.warning("Langfuse not configured for Claude LLM service")
        
        self.extraction_prompt = '''
Ты - эксперт по извлечению данных о мероприятиях из немецких постеров/афиш.

Извлеки из изображения следующую информацию о мероприятии:

1. title (название) - полное название мероприятия
2. venue (место) - название места проведения
3. address (адрес) - полный адрес если указан
4. start_datetime (дата/время начала) - в формате "YYYY-MM-DD HH:MM"
5. end_datetime (время окончания) - если указано, в формате "YYYY-MM-DD HH:MM"
6. price (цена) - цена билета/входа, если указана
7. is_free (бесплатно) - true если мероприятие бесплатное
8. organizer_contact (контакты) - телефон, email или другие контакты организатора
9. event_url (ссылка) - сайт мероприятия если указан
10. description (описание) - краткое описание мероприятия
11. age_restriction (возрастные ограничения) - если указаны
12. event_types (типы) - массив типов мероприятия из списка: ["концерт", "выставка", "театр", "фестиваль", "лекция", "спорт", "танцы", "кино", "другое"]

ВАЖНО:
- Отвечай ТОЛЬКО в формате JSON
- Все поля обязательны, используй null для отсутствующих данных
- Даты в немецком формате конвертируй в ISO формат
- Для event_types выбирай наиболее подходящие типы из списка
- Если не можешь определить тип, используй ["другое"]

Пример ответа:
{
  "title": "Bach Konzert",
  "venue": "Gewandhaus Leipzig",
  "address": "Augustusplatz 8, 04109 Leipzig",
  "start_datetime": "2024-03-15 19:30",
  "end_datetime": null,
  "price": "25€",
  "is_free": false,
  "organizer_contact": "info@gewandhaus.de",
  "event_url": "https://gewandhaus.de",
  "description": "Klassisches Konzert mit Werken von Bach",
  "age_restriction": null,
  "event_types": ["концерт"]
}
'''
    
    async def extract_event_data(self, image_data: bytes) -> Dict[str, Any]:
        """Извлекает данные о мероприятии из изображения с Langfuse трейсингом."""
        
        start_time = time.time()
        trace = None
        span = None
        
        try:
            # Создаем trace в Langfuse
            if self.langfuse:
                trace = self.langfuse.trace(
                    name="event_extraction",
                    metadata={
                        "model": self.model,
                        "prompt_version": self.prompt_version,
                        "image_size_bytes": len(image_data)
                    }
                )
                span = trace.span(
                    name="claude_api_call",
                    input={
                        "model": self.model,
                        "prompt": self.extraction_prompt[:200] + "...",
                        "image_size": len(image_data)
                    }
                )
            
            # Кодируем изображение в base64
            image_base64 = base64.b64encode(image_data).decode('utf-8')
            
            headers = {
                "Content-Type": "application/json",
                "x-api-key": self.api_key,
                "anthropic-version": "2023-06-01"
            }
            
            payload = {
                "model": self.model,
                "max_tokens": 1000,
                "messages": [
                    {
                        "role": "user",
                        "content": [
                            {
                                "type": "text",
                                "text": self.extraction_prompt
                            },
                            {
                                "type": "image",
                                "source": {
                                    "type": "base64",
                                    "media_type": "image/jpeg",
                                    "data": image_base64
                                }
                            }
                        ]
                    }
                ]
            }
            
            # Отправляем запрос
            async with aiohttp.ClientSession() as session:
                async with session.post(
                    self.base_url,
                    headers=headers,
                    json=payload,
                    timeout=aiohttp.ClientTimeout(total=60)
                ) as response:
                    
                    processing_time = time.time() - start_time
                    
                    if response.status != 200:
                        error_text = await response.text()
                        error_msg = f"Claude API error {response.status}: {error_text}"
                        
                        # Логируем ошибку в Langfuse
                        if span:
                            span.end(
                                output={"error": error_msg},
                                level="ERROR",
                                metadata={
                                    "processing_time_seconds": processing_time,
                                    "status_code": response.status
                                }
                            )
                        
                        logger.error(error_msg)
                        raise Exception(f"Claude API error: {response.status}")
                    
                    result = await response.json()
                    response_text = result["content"][0]["text"]
                    
                    # Получаем usage данные если есть
                    usage = result.get("usage", {})
                    input_tokens = usage.get("input_tokens", 0)
                    output_tokens = usage.get("output_tokens", 0)
                    total_tokens = input_tokens + output_tokens
                    
                    # Парсим JSON из ответа
                    try:
                        json_start = response_text.find('{')
                        json_end = response_text.rfind('}') + 1
                        
                        if json_start == -1 or json_end == 0:
                            raise ValueError("JSON not found in response")
                        
                        json_text = response_text[json_start:json_end]
                        extracted_data = json.loads(json_text)
                        
                        # Логируем успешный результат в Langfuse
                        if span:
                            span.end(
                                output={
                                    "extracted_fields": extracted_data,
                                    "raw_response": response_text
                                },
                                metadata={
                                    "processing_time_seconds": processing_time,
                                    "input_tokens": input_tokens,
                                    "output_tokens": output_tokens,
                                    "total_tokens": total_tokens,
                                    "event_title": extracted_data.get("title", "Unknown")
                                }
                            )
                        
                        # Сохраняем данные для аналитики
                        self._last_extraction_analytics = {
                            "processing_time": processing_time,
                            "tokens_used": total_tokens,
                            "raw_response": response_text,
                            "extracted_data": extracted_data,
                            "input_tokens": input_tokens,
                            "output_tokens": output_tokens
                        }
                        
                        logger.info(f"Successfully extracted event data: {extracted_data.get('title', 'Unknown')} (tokens: {total_tokens}, time: {processing_time:.2f}s)")
                        return extracted_data
                        
                    except (json.JSONDecodeError, ValueError) as e:
                        error_msg = f"Invalid JSON response from Claude: {e}"
                        
                        # Логируем ошибку парсинга в Langfuse
                        if span:
                            span.end(
                                output={
                                    "error": error_msg,
                                    "raw_response": response_text
                                },
                                level="ERROR",
                                metadata={
                                    "processing_time_seconds": processing_time,
                                    "parsing_error": str(e)
                                }
                            )
                        
                        logger.error(f"Failed to parse JSON from Claude response: {e}")
                        logger.error(f"Raw response: {response_text}")
                        raise Exception(error_msg)
        
        except Exception as e:
            processing_time = time.time() - start_time
            
            # Логируем общую ошибку в Langfuse
            if span and not span.end_time:  # Если span еще не закрыт
                span.end(
                    output={"error": str(e)},
                    level="ERROR",
                    metadata={"processing_time_seconds": processing_time}
                )
            
            logger.error(f"LLM extraction failed after {processing_time:.2f}s: {e}")
            raise
    
    async def get_extraction_analytics(self, image_data: bytes, extracted_data: Dict[str, Any]) -> LLMExtraction:
        """Возвращает реальные аналитические данные последнего извлечения."""
        
        # Используем данные от последнего вызова extract_event_data
        analytics = getattr(self, '_last_extraction_analytics', {})
        
        return LLMExtraction(
            timestamp=datetime.utcnow(),
            model_name=self.model,
            prompt_version=self.prompt_version,
            raw_response=analytics.get('raw_response', json.dumps(extracted_data)),
            extracted_fields=extracted_data,
            processing_time_seconds=analytics.get('processing_time', 0.0),
            confidence_score=None  # Claude не возвращает confidence score
        )


class GPT4VisionLLMService(LLMServiceInterface):
    """OpenAI GPT-4 Vision implementation с Langfuse трейсингом."""
    
    def __init__(self, api_key: str, model: str = "gpt-4-vision-preview", langfuse_secret_key: Optional[str] = None, langfuse_public_key: Optional[str] = None, langfuse_host: Optional[str] = None):
        self.api_key = api_key
        self.model = model
        self.base_url = "https://api.openai.com/v1/chat/completions"
        self.prompt_version = "v1.0"
        
        # Инициализация Langfuse
        self.langfuse = None
        if LANGFUSE_AVAILABLE and langfuse_secret_key and langfuse_public_key:
            self.langfuse = Langfuse(
                secret_key=langfuse_secret_key,
                public_key=langfuse_public_key,
                host=langfuse_host or "https://cloud.langfuse.com"
            )
            logger.info("Langfuse initialized for GPT-4V LLM service")
        else:
            logger.warning("Langfuse not configured for GPT-4V LLM service")
        
        self.extraction_prompt = '''
Ты - эксперт по извлечению данных о мероприятиях из немецких постеров/афиш.

Извлеки из изображения следующую информацию о мероприятии:

1. title (название) - полное название мероприятия
2. venue (место) - название места проведения  
3. address (адрес) - полный адрес если указан
4. start_datetime (дата/время начала) - в формате "YYYY-MM-DD HH:MM"
5. end_datetime (время окончания) - если указано, в формате "YYYY-MM-DD HH:MM"
6. price (цена) - цена билета/входа, если указана
7. is_free (бесплатно) - true если мероприятие бесплатное
8. organizer_contact (контакты) - телефон, email или другие контакты организатора
9. event_url (ссылка) - сайт мероприятия если указан
10. description (описание) - краткое описание мероприятия
11. age_restriction (возрастные ограничения) - если указаны
12. event_types (типы) - массив типов мероприятия из списка: ["концерт", "выставка", "театр", "фестиваль", "лекция", "спорт", "танцы", "кино", "другое"]

ВАЖНО:
- Отвечай ТОЛЬКО в формате JSON
- Все поля обязательны, используй null для отсутствующих данных
- Даты в немецком формате конвертируй в ISO формат
- Для event_types выбирай наиболее подходящие типы из списка
- Если не можешь определить тип, используй ["другое"]
'''
    
    async def extract_event_data(self, image_data: bytes) -> Dict[str, Any]:
        """Извлекает данные о мероприятии из изображения через GPT-4V с Langfuse трейсингом."""
        
        start_time = time.time()
        trace = None
        span = None
        
        try:
            # Создаем trace в Langfuse
            if self.langfuse:
                trace = self.langfuse.trace(
                    name="event_extraction_gpt4v",
                    metadata={
                        "model": self.model,
                        "prompt_version": self.prompt_version,
                        "image_size_bytes": len(image_data)
                    }
                )
                span = trace.span(
                    name="openai_api_call",
                    input={
                        "model": self.model,
                        "prompt": self.extraction_prompt[:200] + "...",
                        "image_size": len(image_data)
                    }
                )
            
            # Кодируем изображение в base64
            image_base64 = base64.b64encode(image_data).decode('utf-8')
            
            headers = {
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.api_key}"
            }
            
            payload = {
                "model": self.model,
                "messages": [
                    {
                        "role": "user",
                        "content": [
                            {
                                "type": "text",
                                "text": self.extraction_prompt
                            },
                            {
                                "type": "image_url",
                                "image_url": {
                                    "url": f"data:image/jpeg;base64,{image_base64}",
                                    "detail": "high"
                                }
                            }
                        ]
                    }
                ],
                "max_tokens": 1000
            }
            
            async with aiohttp.ClientSession() as session:
                async with session.post(
                    self.base_url,
                    headers=headers,
                    json=payload,
                    timeout=aiohttp.ClientTimeout(total=60)
                ) as response:
                    
                    processing_time = time.time() - start_time
                    
                    if response.status != 200:
                        error_text = await response.text()
                        error_msg = f"OpenAI API error {response.status}: {error_text}"
                        
                        if span:
                            span.end(
                                output={"error": error_msg},
                                level="ERROR",
                                metadata={
                                    "processing_time_seconds": processing_time,
                                    "status_code": response.status
                                }
                            )
                        
                        logger.error(error_msg)
                        raise Exception(f"OpenAI API error: {response.status}")
                    
                    result = await response.json()
                    response_text = result["choices"][0]["message"]["content"]
                    
                    # Получаем usage данные
                    usage = result.get("usage", {})
                    prompt_tokens = usage.get("prompt_tokens", 0)
                    completion_tokens = usage.get("completion_tokens", 0)
                    total_tokens = usage.get("total_tokens", 0)
                    
                    # Парсим JSON
                    try:
                        json_start = response_text.find('{')
                        json_end = response_text.rfind('}') + 1
                        
                        if json_start == -1 or json_end == 0:
                            raise ValueError("JSON not found in response")
                        
                        json_text = response_text[json_start:json_end]
                        extracted_data = json.loads(json_text)
                        
                        # Логируем успешный результат в Langfuse
                        if span:
                            span.end(
                                output={
                                    "extracted_fields": extracted_data,
                                    "raw_response": response_text
                                },
                                metadata={
                                    "processing_time_seconds": processing_time,
                                    "prompt_tokens": prompt_tokens,
                                    "completion_tokens": completion_tokens,
                                    "total_tokens": total_tokens,
                                    "event_title": extracted_data.get("title", "Unknown")
                                }
                            )
                        
                        # Сохраняем данные для аналитики
                        self._last_extraction_analytics = {
                            "processing_time": processing_time,
                            "tokens_used": total_tokens,
                            "raw_response": response_text,
                            "extracted_data": extracted_data,
                            "prompt_tokens": prompt_tokens,
                            "completion_tokens": completion_tokens
                        }
                        
                        logger.info(f"Successfully extracted event data with GPT-4V: {extracted_data.get('title', 'Unknown')} (tokens: {total_tokens}, time: {processing_time:.2f}s)")
                        return extracted_data
                        
                    except (json.JSONDecodeError, ValueError) as e:
                        error_msg = f"Invalid JSON response from GPT-4V: {e}"
                        
                        if span:
                            span.end(
                                output={
                                    "error": error_msg,
                                    "raw_response": response_text
                                },
                                level="ERROR",
                                metadata={
                                    "processing_time_seconds": processing_time,
                                    "parsing_error": str(e)
                                }
                            )
                        
                        logger.error(f"Failed to parse JSON from GPT-4V response: {e}")
                        raise Exception(error_msg)
        
        except Exception as e:
            processing_time = time.time() - start_time
            
            if span and not span.end_time:
                span.end(
                    output={"error": str(e)},
                    level="ERROR",
                    metadata={"processing_time_seconds": processing_time}
                )
            
            logger.error(f"GPT-4V extraction failed after {processing_time:.2f}s: {e}")
            raise
    
    async def get_extraction_analytics(self, image_data: bytes, extracted_data: Dict[str, Any]) -> LLMExtraction:
        """Возвращает реальные аналитические данные последнего извлечения."""
        
        analytics = getattr(self, '_last_extraction_analytics', {})
        
        return LLMExtraction(
            timestamp=datetime.utcnow(),
            model_name=self.model,
            prompt_version=self.prompt_version,
            raw_response=analytics.get('raw_response', json.dumps(extracted_data)),
            extracted_fields=extracted_data,
            processing_time_seconds=analytics.get('processing_time', 0.0),
            confidence_score=None  # GPT-4V не возвращает confidence
        )


class MultiLLMService(LLMServiceInterface):
    """Сервис с поддержкой нескольких LLM провайдеров и fallback с общим Langfuse трейсингом."""
    
    def __init__(self, primary_service: LLMServiceInterface, fallback_service: Optional[LLMServiceInterface] = None):
        self.primary_service = primary_service
        self.fallback_service = fallback_service
        
        # Используем Langfuse от primary сервиса
        self.langfuse = getattr(primary_service, 'langfuse', None)
    
    async def extract_event_data(self, image_data: bytes) -> Dict[str, Any]:
        """Извлекает данные с primary сервисом, при ошибке использует fallback."""
        
        trace = None
        if self.langfuse:
            trace = self.langfuse.trace(
                name="multi_llm_extraction",
                metadata={
                    "primary_service": self.primary_service.__class__.__name__,
                    "fallback_service": self.fallback_service.__class__.__name__ if self.fallback_service else None,
                    "image_size_bytes": len(image_data)
                }
            )
        
        try:
            if trace:
                primary_span = trace.span(name="primary_service_attempt")
            
            result = await self.primary_service.extract_event_data(image_data)
            
            if trace:
                primary_span.end(
                    output={"success": True, "service_used": "primary"},
                    metadata={"event_title": result.get("title", "Unknown")}
                )
            
            return result
            
        except Exception as e:
            if trace:
                primary_span.end(
                    output={"success": False, "error": str(e)},
                    level="WARNING"
                )
            
            logger.warning(f"Primary LLM service failed: {e}")
            
            if self.fallback_service:
                logger.info("Trying fallback LLM service...")
                
                try:
                    if trace:
                        fallback_span = trace.span(name="fallback_service_attempt")
                    
                    result = await self.fallback_service.extract_event_data(image_data)
                    
                    if trace:
                        fallback_span.end(
                            output={"success": True, "service_used": "fallback"},
                            metadata={"event_title": result.get("title", "Unknown")}
                        )
                    
                    return result
                    
                except Exception as fallback_error:
                    if trace:
                        fallback_span.end(
                            output={"success": False, "error": str(fallback_error)},
                            level="ERROR"
                        )
                    
                    logger.error(f"Fallback LLM service also failed: {fallback_error}")
                    raise Exception(f"Both primary and fallback LLM services failed. Primary: {e}, Fallback: {fallback_error}")
            else:
                raise
    
    async def get_extraction_analytics(self, image_data: bytes, extracted_data: Dict[str, Any]) -> LLMExtraction:
        """Возвращает аналитику от использованного сервиса."""
        
        # Пытаемся получить аналитику от primary сервиса
        try:
            return await self.primary_service.get_extraction_analytics(image_data, extracted_data)
        except:
            # Если не получилось, пробуем fallback
            if self.fallback_service:
                return await self.fallback_service.get_extraction_analytics(image_data, extracted_data)
            else:
                # Возвращаем базовую аналитику
                return LLMExtraction(
                    timestamp=datetime.utcnow(),
                    model_name="multi_llm_service",
                    prompt_version="v1.0",
                    raw_response=json.dumps(extracted_data),
                    extracted_fields=extracted_data,
                    processing_time_seconds=0.0,
                    confidence_score=None
                )