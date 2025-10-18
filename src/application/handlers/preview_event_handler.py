"""Handler для предпросмотра мероприятия."""

from ..commands.preview_event import PreviewEventCommand
from ..interfaces.repositories import SessionRepositoryInterface
from ..interfaces.services import PostFormatterServiceInterface
from ...domain.entities.session import SessionState
from ...domain.exceptions.session_exceptions import SessionExpiredError, SessionStateError


class PreviewEventHandler:
    """Обработчик команды предпросмотра мероприятия."""
    
    def __init__(
        self,
        session_repository: SessionRepositoryInterface,
        post_formatter_service: PostFormatterServiceInterface
    ):
        self._session_repository = session_repository
        self._post_formatter_service = post_formatter_service
    
    async def handle(self, command: PreviewEventCommand) -> str:
        """
        Обрабатывает команду предпросмотра мероприятия.
        
        Возвращает отформатированный предпросмотр поста.
        """
        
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
        valid_states = [SessionState.DISPLAYING_EXTRACTED, SessionState.EDITING_FIELDS]
        if session.state not in valid_states:
            raise SessionStateError(f"Нельзя создать предпросмотр в состоянии {session.state.value}")
        
        # 5. Проверяем наличие мероприятия
        if not session.event:
            raise ValueError("В сессии отсутствует мероприятие для предпросмотра")
        
        # 6. Проверяем базовую валидность мероприятия
        if not session.event.is_valid_basic():
            missing_fields = []
            if not session.event.title.strip():
                missing_fields.append("название")
            if not session.event.start_datetime:
                missing_fields.append("дата и время")
            if not session.event.venue.strip():
                missing_fields.append("место проведения")
            
            raise ValueError(f"Мероприятие не готово для предпросмотра. Недостающие поля: {', '.join(missing_fields)}")
        
        # 7. Генерируем предпросмотр поста
        formatted_preview = self._post_formatter_service.format_event_preview(session.event)
        
        # 8. Переводим сессию в состояние предпросмотра
        session.transition_to(SessionState.PREVIEW)
        session.add_system_message("Создан предпросмотр мероприятия")
        
        # 9. Сохраняем изменения
        await self._session_repository.save(session)
        
        return formatted_preview