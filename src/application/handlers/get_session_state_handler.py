"""Handler для получения состояния сессии."""

from typing import Dict
from ..queries.get_session_state import GetSessionStateQuery, SessionStateResponse
from ..interfaces.repositories import SessionRepositoryInterface
from ..interfaces.services import PostFormatterServiceInterface
from ...domain.entities.session import SessionState
from ...domain.exceptions.session_exceptions import SessionExpiredError


class GetSessionStateHandler:
    """Обработчик запроса состояния сессии."""
    
    def __init__(
        self,
        session_repository: SessionRepositoryInterface,
        post_formatter_service: PostFormatterServiceInterface
    ):
        self._session_repository = session_repository
        self._post_formatter_service = post_formatter_service
    
    async def handle(self, query: GetSessionStateQuery) -> SessionStateResponse:
        """Обрабатывает запрос состояния сессии."""
        
        # 1. Получаем сессию
        session = await self._session_repository.get_by_id(query.session_id)
        if not session:
            raise ValueError(f"Сессия {query.session_id} не найдена")
        
        # 2. Проверяем права доступа
        if session.admin_id != query.admin_id:
            raise PermissionError(f"Пользователь {query.admin_id} не имеет доступа к сессии {query.session_id}")
        
        # 3. Проверяем истечение сессии
        if session.is_expired():
            session.transition_to(SessionState.EXPIRED)
            await self._session_repository.delete(session.id)
            raise SessionExpiredError("Сессия истекла")
        
        # 4. Собираем информацию о редактируемых полях
        editable_fields = self._get_editable_fields() if session.event else {}
        
        # 5. Получаем недостающие поля для календаря
        missing_calendar_fields = []
        if session.event:
            missing_calendar_fields = session.event.get_missing_calendar_fields()
        
        # 6. Генерируем предпросмотр поста (если есть мероприятие)
        formatted_preview = None
        if session.event and session.state in [SessionState.EDITING_FIELDS, SessionState.PREVIEW]:
            try:
                formatted_preview = self._post_formatter_service.format_event_preview(session.event)
            except Exception:
                # Если не удалось сформировать предпросмотр, не ломаем весь запрос
                formatted_preview = None
        
        # 7. Формируем ответ
        return SessionStateResponse(
            session=session,
            is_expired=False,
            editable_fields=editable_fields,
            missing_calendar_fields=missing_calendar_fields,
            formatted_event_preview=formatted_preview
        )
    
    def _get_editable_fields(self) -> Dict[str, str]:
        """Возвращает словарь редактируемых полей с их отображаемыми именами."""
        return {
            "title": "Название",
            "start_datetime": "Дата и время",
            "end_datetime": "Время окончания",
            "venue": "Место проведения",
            "address": "Адрес",
            "price": "Цена",
            "is_free": "Бесплатное",
            "organizer_contact": "Контакты организатора",
            "event_url": "Ссылка на мероприятие",
            "description": "Описание",
            "age_restriction": "Возрастные ограничения",
            "event_types": "Типы мероприятия"
        }