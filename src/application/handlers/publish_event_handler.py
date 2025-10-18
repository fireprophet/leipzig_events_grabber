"""Handler для публикации мероприятия."""

from ..commands.publish_event import PublishEventCommand
from ..interfaces.repositories import SessionRepositoryInterface, EventRepositoryInterface, AnalyticsRepositoryInterface
from ..interfaces.services import TelegramServiceInterface, PostFormatterServiceInterface
from ...domain.entities.session import SessionState
from ...domain.exceptions.session_exceptions import SessionExpiredError, SessionStateError


class PublishEventHandler:
    """Обработчик команды публикации мероприятия."""
    
    def __init__(
        self,
        session_repository: SessionRepositoryInterface,
        event_repository: EventRepositoryInterface,
        analytics_repository: AnalyticsRepositoryInterface,
        telegram_service: TelegramServiceInterface,
        post_formatter_service: PostFormatterServiceInterface,
        channel_id: str
    ):
        self._session_repository = session_repository
        self._event_repository = event_repository
        self._analytics_repository = analytics_repository
        self._telegram_service = telegram_service
        self._post_formatter_service = post_formatter_service
        self._channel_id = channel_id
    
    async def handle(self, command: PublishEventCommand) -> str:
        """
        Обрабатывает команду публикации мероприятия.
        
        Возвращает ID опубликованного мероприятия.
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
        
        # 4. Проверяем готовность к публикации
        if not session.is_ready_for_publishing():
            if session.state != SessionState.PREVIEW:
                raise SessionStateError(f"Нельзя публиковать в состоянии {session.state.value}. Сначала создайте предпросмотр.")
            if not session.event or not session.event.is_valid_basic():
                raise ValueError("Мероприятие не готово к публикации. Проверьте обязательные поля.")
        
        # 5. Форматируем итоговый пост
        formatted_post = self._post_formatter_service.format_event_post(session.event)
        
        # 6. Публикуем пост в канал
        try:
            published_message_id = await self._telegram_service.publish_post(
                channel_id=self._channel_id,
                text=formatted_post,
                image_data=session.original_image_data
            )
            session.add_system_message(f"Мероприятие опубликовано в канал, message_id: {published_message_id}")
            
        except Exception as e:
            session.add_system_message(f"Ошибка при публикации в канал: {str(e)}")
            raise Exception(f"Не удалось опубликовать мероприятие в канал: {str(e)}")
        
        # 7. Сохраняем мероприятие в БД
        try:
            event_id = await self._event_repository.save(session.event)
            session.add_system_message(f"Мероприятие сохранено в БД, event_id: {event_id}")
            
        except Exception as e:
            session.add_system_message(f"Ошибка при сохранении в БД: {str(e)}")
            # TODO: Здесь можно добавить логику компенсации (удаление поста из канала)
            raise Exception(f"Мероприятие опубликовано в канал, но не удалось сохранить в БД: {str(e)}")
        
        # 8. Очищаем сообщения в чате пользователя
        try:
            message_ids = session.get_all_message_ids()
            if message_ids:
                await self._telegram_service.delete_messages(command.admin_id, message_ids)
                session.add_system_message(f"Очищено {len(message_ids)} сообщений из чата")
        except Exception as e:
            # Ошибка очистки чата не критична
            session.add_system_message(f"Не удалось очистить чат: {str(e)}")
        
        # 9. Завершаем сессию
        session.transition_to(SessionState.PUBLISHED)
        
        # 10. Сохраняем сессию в аналитику
        try:
            await self._analytics_repository.save_completed_session(session)
        except Exception as e:
            # Ошибка сохранения аналитики не критична
            session.add_system_message(f"Не удалось сохранить аналитику: {str(e)}")
        
        # 11. Удаляем сессию из Redis
        try:
            await self._session_repository.delete(session.id)
        except Exception as e:
            # Ошибка удаления сессии не критична
            pass
        
        return event_id