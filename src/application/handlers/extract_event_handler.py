"""Handler для извлечения данных мероприятия из изображения."""

import asyncio
from datetime import datetime
from typing import Dict, Any

from ..commands.extract_event import ExtractEventCommand
from ..interfaces.repositories import SessionRepositoryInterface, AnalyticsRepositoryInterface
from ..interfaces.services import LLMServiceInterface, TelegramServiceInterface
from ...domain.entities.session import Session, SessionState, LLMExtraction
from ...domain.entities.event import Event
from ...domain.value_objects.event_type import EventType
from ...domain.exceptions.session_exceptions import SessionStateError


class ExtractEventHandler:
    """Обработчик команды извлечения данных мероприятия."""
    
    def __init__(
        self,
        llm_service: LLMServiceInterface,
        session_repository: SessionRepositoryInterface,
        analytics_repository: AnalyticsRepositoryInterface,
        telegram_service: TelegramServiceInterface,
        channel_id: str,
        max_retries: int = 3,
        timeout_seconds: int = 30
    ):
        self._llm_service = llm_service
        self._session_repository = session_repository
        self._analytics_repository = analytics_repository
        self._telegram_service = telegram_service
        self._channel_id = channel_id
        self._max_retries = max_retries
        self._timeout_seconds = timeout_seconds
    
    async def handle(self, command: ExtractEventCommand) -> str:
        """
        Обрабатывает команду извлечения данных мероприятия.
        
        Возвращает session_id созданной сессии.
        """
        print(f"DEBUG: Starting extraction for user {command.admin_id}")
        
        # 1. Проверяем административные права ПЕРВЫМ делом
        print(f"DEBUG: Checking admin permissions")
        is_admin = await self._telegram_service.check_admin_permissions(
            command.admin_id, self._channel_id
        )
        if not is_admin:
            raise PermissionError(f"Пользователь {command.admin_id} не является администратором канала")
        print(f"DEBUG: Admin permissions OK")
        
        # 2. Отменяем активные сессии этого админа с уведомлением
        print(f"DEBUG: Canceling existing sessions")
        await self._cancel_existing_sessions(command)
        print(f"DEBUG: Existing sessions canceled")
        
        # 3. Создаем новую сессию
        session = Session(
            admin_id=command.admin_id,
            chat_id=command.chat_id
        )
        
        # 4. Сохраняем изображение и добавляем сообщение в историю
        session.original_image_data = command.image_data
        if command.message_id:
            session.add_user_action("Загрузил изображение афиши", command.message_id)
        else:
            session.add_user_action("Загрузил изображение афиши")
        
        # 5. Переводим в состояние обработки
        session.transition_to(SessionState.PROCESSING_IMAGE)
        await self._session_repository.save(session)
        
        # 6. Извлекаем данные с retry логикой
        print(f"DEBUG: Starting LLM extraction")
        extracted_data = await self._extract_with_retry(session, command.image_data)
        print(f"DEBUG: LLM extraction completed, data: {list(extracted_data.keys()) if extracted_data else 'None'}")
        
        # 7. Создаем Event из извлеченных данных
        print(f"DEBUG: Creating Event object")
        event = self._create_event_from_data(extracted_data)
        print(f"DEBUG: Event created: {event.title}")
        session.set_event(event)
        print(f"DEBUG: Event set to session")
        
        # 8. Переводим в состояние отображения данных
        print(f"DEBUG: Transitioning to DISPLAYING_EXTRACTED")
        session.transition_to(SessionState.DISPLAYING_EXTRACTED)
        print(f"DEBUG: Saving session to repository")
        await self._session_repository.save(session)
        print(f"DEBUG: Session saved, returning session.id: {session.id}")
        
        # 9. Отправляем результат извлечения администратору
        print(f"DEBUG: Sending extraction result to admin")
        await self._telegram_service.send_extraction_result(
            chat_id=command.chat_id,
            session_id=session.id,
            event=event
        )
        print(f"DEBUG: Extraction result sent to admin")
        
        return session.id
    
    async def _cancel_existing_sessions(self, command: ExtractEventCommand):
        """Отменяет существующие активные сессии с уведомлением пользователя."""
        existing_sessions = await self._session_repository.get_by_admin_id(command.admin_id)
        active_sessions = [s for s in existing_sessions if not s.is_expired()]
        
        for session in active_sessions:
            # 1. Логируем отмену
            session.add_system_message("Сессия отменена из-за создания новой сессии")
            session.transition_to(SessionState.CANCELLED)
            
            # 2. Уведомляем пользователя (простое сообщение)
            await self._telegram_service.send_message(
                chat_id=command.chat_id,
                text="⚠️ Предыдущая сессия отменена. Начинаю обработку нового изображения."
            )
            
            # 3. Удаляем старые сообщения UI (очищаем чат)
            old_message_ids = session.get_all_message_ids()
            if old_message_ids:
                await self._telegram_service.delete_messages(command.chat_id, old_message_ids)
            
            # 4. Сохраняем в аналитику
            await self._analytics_repository.save_completed_session(session)
            
            # 5. Удаляем из Redis
            await self._session_repository.delete(session.id)
    
    async def _extract_with_retry(self, session: Session, image_data: bytes) -> Dict[str, Any]:
        """Извлекает данные с повторными попытками."""
        last_exception = None
        
        for attempt in range(self._max_retries):
            try:
                # Вызов LLM с таймаутом
                extracted_data = await asyncio.wait_for(
                    self._llm_service.extract_event_data(image_data),
                    timeout=self._timeout_seconds
                )
                
                # Получаем аналитические данные и сохраняем
                analytics = await self._llm_service.get_extraction_analytics(image_data, extracted_data)
                session.add_llm_extraction(analytics)
                
                return extracted_data
                
            except (TimeoutError, ConnectionError, Exception) as e:
                last_exception = e
                session.increment_retry_count()
                
                if attempt == self._max_retries - 1:
                    # Последняя попытка неудачна
                    session.add_system_message(f"Извлечение данных неудачно после {self._max_retries} попыток: {str(e)}")
                    session.transition_to(SessionState.CANCELLED)
                    await self._session_repository.save(session)
                    raise Exception(f"Не удалось извлечь данные мероприятия после {self._max_retries} попыток. Последняя ошибка: {str(e)}")
                
                # Exponential backoff
                wait_time = 2 ** attempt
                session.add_system_message(f"Попытка {attempt + 1} неудачна, повтор через {wait_time} сек: {str(e)}")
                await self._session_repository.save(session)
                await asyncio.sleep(wait_time)
        
        # Этот код не должен выполниться, но на всякий случай
        raise Exception(f"Неожиданная ошибка при извлечении данных: {str(last_exception)}")
    
    def _create_event_from_data(self, extracted_data: Dict[str, Any]) -> Event:
        """Создает Event из извлеченных LLM данных."""
        event = Event()
        
        # Обязательные поля (с защитой от None)
        event.title = (extracted_data.get("title") or "").strip()
        event.venue = (extracted_data.get("venue") or "").strip()
        event.address = (extracted_data.get("address") or "").strip()
        
        # Дата и время
        if "start_datetime" in extracted_data:
            event.start_datetime = self._parse_datetime(extracted_data["start_datetime"])
        if "end_datetime" in extracted_data:
            event.end_datetime = self._parse_datetime(extracted_data["end_datetime"])
        
        # Финансовая информация
        event.price = extracted_data.get("price", "").strip() if extracted_data.get("price") else None
        event.is_free = extracted_data.get("is_free", False)
        
        # Контакты и описание (с защитой от None)
        event.organizer_contact = (extracted_data.get("organizer_contact") or "").strip()
        event.event_url = (extracted_data.get("event_url") or "").strip() if extracted_data.get("event_url") else None
        event.description = (extracted_data.get("description") or "").strip()
        event.age_restriction = (extracted_data.get("age_restriction") or "").strip() if extracted_data.get("age_restriction") else None
        
        # Типы мероприятий
        if "event_types" in extracted_data:
            types = extracted_data["event_types"]
            if isinstance(types, list):
                for type_name in types:
                    try:
                        event_type = EventType(type_name.lower())
                        event.add_event_type(event_type)
                    except ValueError:
                        # Неизвестный тип, добавляем как OTHER
                        event.add_event_type(EventType.OTHER)
            elif isinstance(types, str):
                try:
                    event_type = EventType(types.lower())
                    event.add_event_type(event_type)
                except ValueError:
                    event.add_event_type(EventType.OTHER)
        
        # Если типов нет, добавляем OTHER по умолчанию
        if not event.event_types:
            event.add_event_type(EventType.OTHER)
        
        return event
    
    def _parse_datetime(self, datetime_str: str) -> datetime:
        """Парсит строку даты/времени в datetime объект."""
        if not datetime_str:
            return None
        
        # Попробуем различные форматы
        formats = [
            "%Y-%m-%dT%H:%M:%SZ",      # ISO format with Z
            "%Y-%m-%dT%H:%M:%S",       # ISO format without Z
            "%Y-%m-%d %H:%M:%S",
            "%Y-%m-%d %H:%M",
            "%d.%m.%Y %H:%M",
            "%d/%m/%Y %H:%M",
            "%Y-%m-%d",
            "%d.%m.%Y",
            "%d/%m/%Y"
        ]
        
        for fmt in formats:
            try:
                return datetime.strptime(datetime_str, fmt)
            except ValueError:
                continue
        
        # Если не удалось распарсить, возвращаем None
        return None