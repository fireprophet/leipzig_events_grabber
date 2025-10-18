"""Handler для обновления поля мероприятия."""

from datetime import datetime
from ..commands.update_event_field import UpdateEventFieldCommand
from ..interfaces.repositories import SessionRepositoryInterface
from ..interfaces.services import TelegramServiceInterface
from ...domain.entities.session import SessionState
from ...domain.exceptions.session_exceptions import SessionExpiredError, SessionStateError
from ...domain.value_objects.event_type import EventType


class UpdateEventFieldHandler:
    """Обработчик команды обновления поля мероприятия."""
    
    def __init__(
        self,
        session_repository: SessionRepositoryInterface,
        telegram_service: TelegramServiceInterface
    ):
        self._session_repository = session_repository
        self._telegram_service = telegram_service
    
    async def handle(self, command: UpdateEventFieldCommand) -> None:
        """Обрабатывает команду обновления поля мероприятия."""
        
        # 1. Получаем сессию
        session = await self._session_repository.get_by_id(command.session_id)
        if not session:
            raise ValueError(f"Сессия {command.session_id} не найдена")
        
        # 2. Проверяем права доступа
        if session.admin_id != command.admin_id:
            raise PermissionError(f"Пользователь {command.admin_id} не имеет доступа к сессии {command.session_id}")
        
        # 3. Проверяем истечение сессии
        if session.is_expired():
            session.transition_to(SessionState.EXPIRED)
            await self._session_repository.delete(session.id)
            raise SessionExpiredError("Сессия истекла")
        
        # 4. Проверяем состояние сессии
        if session.state not in [SessionState.DISPLAYING_EXTRACTED, SessionState.EDITING_FIELDS]:
            raise SessionStateError(f"Нельзя редактировать поля в состоянии {session.state.value}")
        
        # 5. Проверяем наличие мероприятия
        if not session.event:
            raise ValueError("В сессии отсутствует мероприятие для редактирования")
        
        # 6. Сохраняем старое значение для аналитики
        old_value = self._get_field_value(session.event, command.field_name)
        
        # 7. Обновляем поле с специальной обработкой
        await self._update_field(session, command.field_name, command.new_value)
        
        # 8. Записываем корректировку для аналитики
        session.add_field_correction(command.field_name, old_value, command.new_value)
        
        # 9. Обновляем состояние сессии
        session.transition_to(SessionState.EDITING_FIELDS)
        
        # 10. Сохраняем изменения
        await self._session_repository.save(session)
    
    def _get_field_value(self, event, field_name: str):
        """Получает текущее значение поля."""
        if field_name == "event_types":
            return list(event.event_types)
        return getattr(event, field_name, None)
    
    async def _update_field(self, session, field_name: str, new_value):
        """Обновляет поле с специальной обработкой для разных типов полей."""
        
        if field_name == "event_types":
            # Специальная обработка для типов мероприятий
            await self._update_event_types(session, new_value)
        elif field_name in ["start_datetime", "end_datetime"]:
            # Специальная обработка для дат - парсим строку в datetime
            parsed_datetime = self._parse_datetime(new_value)
            session.event.update_field(field_name, parsed_datetime)
        else:
            # Обычное обновление поля
            session.event.update_field(field_name, new_value)
        
        # Добавляем сообщение в историю
        session.add_user_input(f"Обновлено поле '{field_name}': {new_value}")
    
    async def _update_event_types(self, session, new_types):
        """Обновляет типы мероприятия."""
        # Очищаем текущие типы
        session.event.event_types.clear()
        
        # Добавляем новые типы
        if isinstance(new_types, list):
            for type_value in new_types:
                if isinstance(type_value, str):
                    try:
                        event_type = EventType(type_value.lower())
                        session.event.add_event_type(event_type)
                    except ValueError:
                        session.event.add_event_type(EventType.OTHER)
                elif isinstance(type_value, EventType):
                    session.event.add_event_type(type_value)
        elif isinstance(new_types, str):
            try:
                event_type = EventType(new_types.lower())
                session.event.add_event_type(event_type)
            except ValueError:
                session.event.add_event_type(EventType.OTHER)
    
    def _parse_datetime(self, datetime_str: str) -> datetime:
        """Парсит строку даты/времени в datetime объект."""
        if not datetime_str:
            return None
        
        # Попробуем различные форматы
        formats = [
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
        
        # Если не удалось распарсить, поднимаем ошибку
        raise ValueError(f"Не удалось распознать формат даты: {datetime_str}. Используйте формат: 2024-12-20 19:00")