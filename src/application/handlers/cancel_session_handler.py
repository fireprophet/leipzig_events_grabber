"""Handler для отмены сессии."""

from ..commands.cancel_session import CancelSessionCommand
from ..interfaces.repositories import SessionRepositoryInterface, AnalyticsRepositoryInterface
from ..interfaces.services import TelegramServiceInterface
from ...domain.entities.session import SessionState
from ...domain.exceptions.session_exceptions import SessionExpiredError


class CancelSessionHandler:
    """Обработчик команды отмены сессии."""
    
    def __init__(
        self,
        session_repository: SessionRepositoryInterface,
        analytics_repository: AnalyticsRepositoryInterface,
        telegram_service: TelegramServiceInterface
    ):
        self._session_repository = session_repository
        self._analytics_repository = analytics_repository
        self._telegram_service = telegram_service
    
    async def handle(self, command: CancelSessionCommand) -> None:
        """Обрабатывает команду отмены сессии."""
        
        # 1. Получаем сессию
        session = await self._session_repository.get_by_id(command.session_id)
        if not session:
            raise ValueError(f"Сессия {command.session_id} не найдена")
        
        # 2. Проверяем права доступа
        if session.admin_id != command.admin_id:
            raise PermissionError(f"Пользователь {command.admin_id} не имеет доступа к сессии {command.session_id}")
        
        # 3. Проверяем, не истекла ли сессия уже
        if session.is_expired():
            # Сессия уже истекла, просто удаляем её
            await self._session_repository.delete(session.id)
            raise SessionExpiredError("Сессия уже истекла")
        
        # 4. Проверяем состояние сессии
        if session.state in [SessionState.PUBLISHED, SessionState.CANCELLED]:
            raise ValueError(f"Сессия уже завершена со статусом: {session.state.value}")
        
        # 5. Логируем отмену
        session.add_user_action("Пользователь отменил сессию")
        session.transition_to(SessionState.CANCELLED)
        
        # 6. Очищаем сообщения в чате
        try:
            message_ids = session.get_all_message_ids()
            if message_ids:
                await self._telegram_service.delete_messages(command.admin_id, message_ids)
                session.add_system_message(f"Очищено {len(message_ids)} сообщений из чата")
        except Exception as e:
            # Ошибка очистки чата не критична
            session.add_system_message(f"Не удалось очистить чат: {str(e)}")
        
        # 7. Уведомляем пользователя об отмене
        try:
            event_name = session.event.title if session.event and session.event.title else "текущая"
            await self._telegram_service.send_message(
                chat_id=command.admin_id,
                text=f"✅ Сессия отменена.\nМероприятие '{event_name}' не будет опубликовано."
            )
        except Exception as e:
            # Ошибка отправки уведомления не критична
            session.add_system_message(f"Не удалось отправить уведомление об отмене: {str(e)}")
        
        # 8. Сохраняем в аналитику
        try:
            await self._analytics_repository.save_completed_session(session)
        except Exception as e:
            # Ошибка сохранения аналитики не критична
            session.add_system_message(f"Не удалось сохранить аналитику: {str(e)}")
        
        # 9. Удаляем сессию из Redis
        try:
            await self._session_repository.delete(session.id)
        except Exception as e:
            # Ошибка удаления не критична, но логируем
            pass