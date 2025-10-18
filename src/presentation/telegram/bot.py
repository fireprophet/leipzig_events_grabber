"""Main Telegram Bot class."""

import asyncio
import logging
from typing import Dict, Any, Optional
from telegram import Update, Bot
from telegram.ext import Application, CommandHandler, MessageHandler, CallbackQueryHandler, filters

from ...application.commands.extract_event import ExtractEventCommand
from ...application.commands.update_event_field import UpdateEventFieldCommand
from ...application.commands.preview_event import PreviewEventCommand
from ...application.commands.publish_event import PublishEventCommand
from ...application.commands.cancel_session import CancelSessionCommand
from ...application.queries.get_session_state import GetSessionStateQuery

from ...application.handlers.extract_event_handler import ExtractEventHandler
from ...application.handlers.update_event_field_handler import UpdateEventFieldHandler
from ...application.handlers.preview_event_handler import PreviewEventHandler
from ...application.handlers.publish_event_handler import PublishEventHandler
from ...application.handlers.cancel_session_handler import CancelSessionHandler
from ...application.handlers.get_session_state_handler import GetSessionStateHandler

from ...domain.entities.session import SessionState
from ...infrastructure.container import InfrastructureContainer

logger = logging.getLogger(__name__)


class TelegramBot:
    """Основной класс Telegram бота для обработки мероприятий."""
    
    def __init__(self, token: str, container: InfrastructureContainer, channel_id: str):
        self.token = token
        self.container = container
        self.channel_id = channel_id
        
        # Создаем Application
        self.application = Application.builder().token(token).build()
        
        # Handlers будут созданы в start() асинхронно
        self.extract_handler = None
        self.update_field_handler = None
        self.preview_handler = None
        self.publish_handler = None
        self.cancel_handler = None
        self.get_state_handler = None
    
    async def _setup_handlers(self):
        """Настраивает application handlers из Infrastructure container."""
        
        self.extract_handler = ExtractEventHandler(
            llm_service=self.container.get_llm_service(),
            session_repository=await self.container.get_session_repository(),
            analytics_repository=await self.container.get_analytics_repository(),
            telegram_service=self.container.get_telegram_service(),
            channel_id=self.channel_id
        )
        
        self.update_field_handler = UpdateEventFieldHandler(
            session_repository=await self.container.get_session_repository(),
            telegram_service=self.container.get_telegram_service()
        )
        
        self.preview_handler = PreviewEventHandler(
            session_repository=await self.container.get_session_repository(),
            post_formatter_service=self.container.get_post_formatter_service()
        )
        
        self.publish_handler = PublishEventHandler(
            session_repository=await self.container.get_session_repository(),
            event_repository=await self.container.get_event_repository(),
            analytics_repository=await self.container.get_analytics_repository(),
            telegram_service=self.container.get_telegram_service(),
            post_formatter_service=self.container.get_post_formatter_service(),
            channel_id=self.channel_id
        )
        
        self.cancel_handler = CancelSessionHandler(
            session_repository=await self.container.get_session_repository(),
            analytics_repository=await self.container.get_analytics_repository(),
            telegram_service=self.container.get_telegram_service()
        )
        
        self.get_state_handler = GetSessionStateHandler(
            session_repository=await self.container.get_session_repository(),
            post_formatter_service=self.container.get_post_formatter_service()
        )
    
    def _register_telegram_handlers(self):
        """Регистрирует Telegram handlers."""
        
        # Command handlers
        self.application.add_handler(CommandHandler("start", self._handle_start))
        self.application.add_handler(CommandHandler("help", self._handle_help))
        self.application.add_handler(CommandHandler("cancel", self._handle_cancel))
        self.application.add_handler(CommandHandler("status", self._handle_status))
        
        # Photo handler - самый важный для извлечения событий
        self.application.add_handler(MessageHandler(filters.PHOTO, self._handle_photo))
        
        # Text message handler для редактирования полей
        self.application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, self._handle_text))
        
        # Callback query handlers для inline кнопок
        self.application.add_handler(CallbackQueryHandler(self._handle_callback_query))
        
        # Error handler
        self.application.add_error_handler(self._handle_error)
    
    async def _handle_start(self, update: Update, context) -> None:
        """Обработчик команды /start."""
        
        user_id = update.effective_user.id
        chat_id = update.effective_chat.id
        
        # Проверяем права администратора
        telegram_service = self.container.get_telegram_service()
        is_admin = await telegram_service.check_admin_permissions(user_id, self.channel_id)
        
        if not is_admin:
            await update.message.reply_text(
                "❌ У вас нет прав для использования этого бота.\n"
                "Бот доступен только администраторам канала."
            )
            return
        
        welcome_message = (
            "🎉 <b>Добро пожаловать в Leipzig Events Bot!</b>\n\n"
            "Этот бот поможет вам:\n"
            "📸 Извлечь данные мероприятий из афиш\n"
            "✏️ Отредактировать информацию\n"
            "📅 Создать ссылки на календарь\n"
            "📢 Опубликовать в канал\n\n"
            "<b>Как использовать:</b>\n"
            "1. Отправьте фото афиши мероприятия\n"
            "2. Проверьте извлеченные данные\n"
            "3. Отредактируйте при необходимости\n"
            "4. Опубликуйте в канал\n\n"
            "Используйте /help для получения помощи."
        )
        
        await update.message.reply_text(welcome_message, parse_mode="HTML")
    
    async def _handle_help(self, update: Update, context) -> None:
        """Обработчик команды /help."""
        
        help_message = (
            "📖 <b>Справка по использованию бота</b>\n\n"
            "<b>Основные команды:</b>\n"
            "/start - Начать работу с ботом\n"
            "/help - Показать эту справку\n"
            "/status - Проверить текущую сессию\n"
            "/cancel - Отменить текущую сессию\n\n"
            "<b>Процесс работы:</b>\n"
            "1️⃣ Отправьте фото афиши\n"
            "2️⃣ Дождитесь извлечения данных\n"
            "3️⃣ Используйте кнопки для редактирования\n"
            "4️⃣ Нажмите 'Предпросмотр' для проверки\n"
            "5️⃣ Нажмите 'Опубликовать' для публикации\n\n"
            "<b>Поддерживаемые форматы:</b>\n"
            "• JPG, PNG изображения\n"
            "• Афиши на немецком языке\n"
            "• Четкие, читаемые тексты\n\n"
            "❓ Вопросы? Обратитесь к разработчику."
        )
        
        await update.message.reply_text(help_message, parse_mode="HTML")
    
    async def _handle_cancel(self, update: Update, context) -> None:
        """Обработчик команды /cancel."""
        
        user_id = update.effective_user.id
        chat_id = update.effective_chat.id
        
        try:
            # Отменяем текущую сессию
            command = CancelSessionCommand(admin_id=user_id, chat_id=chat_id)
            await self.cancel_handler.handle(command)
            
            await update.message.reply_text(
                "✅ Текущая сессия отменена.\n"
                "Отправьте новое фото для начала новой сессии."
            )
            
        except ValueError:
            await update.message.reply_text(
                "ℹ️ У вас нет активной сессии для отмены."
            )
        except Exception as e:
            logger.error(f"Error cancelling session for user {user_id}: {e}")
            await update.message.reply_text(
                "❌ Произошла ошибка при отмене сессии."
            )
    
    async def _handle_status(self, update: Update, context) -> None:
        """Обработчик команды /status."""
        
        user_id = update.effective_user.id
        
        try:
            # Получаем состояние сессии
            session_repo = await self.container.get_session_repository()
            sessions = await session_repo.get_by_admin_id(user_id)
            
            if not sessions:
                await update.message.reply_text(
                    "ℹ️ У вас нет активных сессий.\n"
                    "Отправьте фото афиши для начала новой сессии."
                )
                return
            
            # Берем первую (и единственную) активную сессию
            session = sessions[0]
            
            state_descriptions = {
                SessionState.AWAITING_IMAGE: "⏳ Ожидание изображения",
                SessionState.PROCESSING_IMAGE: "🔄 Обработка изображения",
                SessionState.DISPLAYING_EXTRACTED: "📝 Данные извлечены",
                SessionState.EDITING_FIELDS: "✏️ Редактирование полей",
                SessionState.PREVIEW: "👁 Предпросмотр",
                SessionState.PUBLISHED: "✅ Опубликовано",
                SessionState.CANCELLED: "❌ Отменено",
                SessionState.EXPIRED: "⏰ Истекло"
            }
            
            status_message = (
                f"📊 <b>Статус сессии</b>\n\n"
                f"🆔 ID: <code>{session.id[:8]}...</code>\n"
                f"📍 Состояние: {state_descriptions.get(session.state, session.state.value)}\n"
                f"🕐 Создана: {session.created_at.strftime('%H:%M:%S')}\n"
            )
            
            if session.event:
                status_message += f"🎭 Мероприятие: <b>{session.event.title}</b>\n"
            
            if session.retry_count > 0:
                status_message += f"🔄 Повторных попыток: {session.retry_count}\n"
            
            await update.message.reply_text(status_message, parse_mode="HTML")
            
        except Exception as e:
            logger.error(f"Error getting status for user {user_id}: {e}")
            await update.message.reply_text(
                "❌ Произошла ошибка при получении статуса."
            )
    
    async def _handle_photo(self, update: Update, context) -> None:
        """Обработчик фото - запускает извлечение данных мероприятия."""
        
        user_id = update.effective_user.id
        chat_id = update.effective_chat.id
        message_id = update.message.message_id
        
        # Проверяем права администратора
        telegram_service = self.container.get_telegram_service()
        is_admin = await telegram_service.check_admin_permissions(user_id, self.channel_id)
        
        if not is_admin:
            await update.message.reply_text(
                "❌ У вас нет прав для использования этого бота."
            )
            return
        
        try:
            # Получаем самое большое фото
            photo = update.message.photo[-1]
            
            # Скачиваем файл
            file_obj = await context.bot.get_file(photo.file_id)
            image_data = await telegram_service.download_file(photo.file_id)
            
            # Отправляем команду на извлечение данных
            command = ExtractEventCommand(
                admin_id=user_id,
                chat_id=chat_id,
                image_data=image_data,
                message_id=message_id
            )
            
            # Показываем индикатор обработки
            processing_msg = await update.message.reply_text(
                "🔄 <b>Обрабатываю изображение...</b>\n"
                "⏳ Извлекаю данные мероприятия, пожалуйста подождите.",
                parse_mode="HTML"
            )
            
            # Запускаем извлечение данных
            print(f"DEBUG BOT: Starting extraction handler")
            session_id = await self.extract_handler.handle(command)
            print(f"DEBUG BOT: Extraction completed, session_id: {session_id}")
            
            # Удаляем сообщение о загрузке
            print(f"DEBUG BOT: Deleting processing message")
            await processing_msg.delete()
            print(f"DEBUG BOT: Processing message deleted")
            
            logger.info(f"Successfully processed image for user {user_id}, session: {session_id}")
            print(f"DEBUG BOT: Process completed successfully")
            
        except Exception as e:
            logger.error(f"Error processing photo for user {user_id}: {e}", exc_info=True)
            print(f"PHOTO PROCESSING ERROR: {e}")  # Принудительный вывод в консоль
            import traceback
            print(f"TRACEBACK: {traceback.format_exc()}")
            await update.message.reply_text(
                "❌ Произошла ошибка при обработке изображения.\n"
                "Попробуйте отправить другое фото или повторите попытку позже."
            )
    
    async def _handle_text(self, update: Update, context) -> None:
        """Обработчик текстовых сообщений - для редактирования полей."""
        
        user_id = update.effective_user.id
        chat_id = update.effective_chat.id
        text = update.message.text.strip()
        
        # Получаем текущую сессию
        try:
            session_repo = await self.container.get_session_repository()
            sessions = await session_repo.get_by_admin_id(user_id)
            
            if not sessions:
                await update.message.reply_text(
                    "ℹ️ У вас нет активной сессии.\n"
                    "Отправьте фото афиши для начала."
                )
                return
            
            session = sessions[0]
            
            # Проверяем, находимся ли в режиме редактирования
            if session.state != SessionState.EDITING_FIELDS or not session.current_editing_field:
                await update.message.reply_text(
                    "ℹ️ Используйте кнопки для редактирования полей мероприятия."
                )
                return
            
            # Обновляем поле
            command = UpdateEventFieldCommand(
                session_id=session.id,
                admin_id=user_id,
                field_name=session.current_editing_field,
                new_value=text
            )
            
            await self.update_field_handler.handle(command)
            
            # Получаем обновленное состояние и показываем
            await self._show_event_editor(chat_id, session.id, user_id)
            
        except Exception as e:
            logger.error(f"Error handling text for user {user_id}: {e}")
            await update.message.reply_text(
                "❌ Произошла ошибка при обновлении поля."
            )
    
    async def _handle_callback_query(self, update: Update, context) -> None:
        """Обработчик callback queries от inline кнопок."""
        
        query = update.callback_query
        user_id = query.from_user.id
        chat_id = query.message.chat_id
        data = query.data
        
        await query.answer()  # Убираем индикатор загрузки
        
        try:
            # Парсим callback data
            if data.startswith("edit_"):
                # Формат: "edit_field_name_session_id" -> извлекаем field_name
                # Убираем "edit_" и находим последний "_" для отделения session_id
                without_edit = data[5:]  # Убираем "edit_"
                last_underscore = without_edit.rfind("_")  # Находим последний "_"
                
                if last_underscore > 0:
                    field_name = without_edit[:last_underscore]  # Всё до последнего "_"
                    session_id = without_edit[last_underscore+1:]  # После последнего "_"
                    await self._handle_edit_field(chat_id, user_id, field_name)
                else:
                    await query.edit_message_text("❌ Некорректная команда редактирования.")
                
            elif data.startswith("preview_"):
                await self._handle_preview(chat_id, user_id)
                
            elif data.startswith("publish_"):
                await self._handle_publish(chat_id, user_id)
                
            elif data.startswith("cancel_"):
                await self._handle_cancel_callback(chat_id, user_id)
                
            elif data.startswith("back_to_edit_"):
                await self._handle_back_to_edit(chat_id, user_id)
                
            else:
                await query.edit_message_text("❌ Неизвестная команда.")
                
        except Exception as e:
            logger.error(f"Error handling callback query {data} for user {user_id}: {e}")
            await query.edit_message_text("❌ Произошла ошибка при обработке команды.")
    
    async def _handle_edit_field(self, chat_id: int, user_id: int, field_name: str) -> None:
        """Обработка редактирования поля."""
        
        # Получаем сессию и устанавливаем поле для редактирования
        session_repo = await self.container.get_session_repository()
        sessions = await session_repo.get_by_admin_id(user_id)
        
        if not sessions:
            return
        
        session = sessions[0]
        session.current_editing_field = field_name
        session.transition_to(SessionState.EDITING_FIELDS)  # Устанавливаем состояние редактирования
        await session_repo.save(session)
        
        # Отправляем инструкцию
        field_names = {
            "title": "название мероприятия",
            "venue": "место проведения", 
            "address": "адрес",
            "datetime": "дату и время",
            "start_datetime": "дату и время начала",
            "end_datetime": "дату и время окончания", 
            "price": "цену билета",
            "description": "описание мероприятия",
            "organizer_contact": "контакт организатора"
        }
        
        # Специальные инструкции для разных типов полей
        field_instructions = {
            "datetime": "📅 Формат: <code>2024-12-20 19:00</code>",
            "start_datetime": "📅 Формат: <code>2024-12-20 19:00</code>",
            "end_datetime": "📅 Формат: <code>2024-12-20 21:00</code>",
            "price": "💰 Примеры: <code>15 EUR</code>, <code>Бесплатно</code>, <code>10-20€</code>"
        }
        
        field_display = field_names.get(field_name, field_name)
        instruction = field_instructions.get(field_name, "")
        
        message_text = f"✏️ <b>Редактирование поля</b>\n\n"
        message_text += f"Введите новое значение для <b>{field_display}</b>:"
        
        if instruction:
            message_text += f"\n\n{instruction}"
        
        await self.application.bot.send_message(
            chat_id=chat_id,
            text=message_text,
            parse_mode="HTML"
        )
    
    async def _handle_preview(self, chat_id: int, user_id: int) -> None:
        """Обработка предпросмотра."""
        
        session_repo = await self.container.get_session_repository()
        sessions = await session_repo.get_by_admin_id(user_id)
        
        if not sessions:
            return
        
        session = sessions[0]
        
        command = PreviewEventCommand(
            session_id=session.id,
            admin_id=user_id
        )
        
        preview_text = await self.preview_handler.handle(command)
        
        # Создаем кнопки для публикации
        from telegram import InlineKeyboardButton, InlineKeyboardMarkup
        
        keyboard = [
            [InlineKeyboardButton("📢 Опубликовать", callback_data=f"publish_{session.id}")],
            [InlineKeyboardButton("✏️ Редактировать", callback_data=f"back_to_edit_{session.id}")],
            [InlineKeyboardButton("❌ Отменить", callback_data=f"cancel_{session.id}")]
        ]
        
        await self.application.bot.send_message(
            chat_id=chat_id,
            text=f"👁 <b>Предпросмотр публикации</b>\n\n{preview_text}",
            parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup(keyboard),
            disable_web_page_preview=False
        )
    
    async def _handle_back_to_edit(self, chat_id: int, user_id: int) -> None:
        """Возврат к редактированию после предпросмотра."""
        
        session_repo = await self.container.get_session_repository()
        sessions = await session_repo.get_by_admin_id(user_id)
        
        if not sessions:
            return
        
        session = sessions[0]
        if not session.event:
            return
        
        # Повторно вызываем send_extraction_result для показа данных события
        await self.container.get_telegram_service().send_extraction_result(
            chat_id=chat_id,
            session_id=session.id,
            event=session.event
        )
    
    async def _handle_publish(self, chat_id: int, user_id: int) -> None:
        """Обработка публикации."""
        
        session_repo = await self.container.get_session_repository()
        sessions = await session_repo.get_by_admin_id(user_id)
        
        if not sessions:
            return
        
        session = sessions[0]
        
        command = PublishEventCommand(
            session_id=session.id,
            admin_id=user_id
        )
        
        message_id = await self.publish_handler.handle(command)
        
        await self.application.bot.send_message(
            chat_id=chat_id,
            text=f"🎉 <b>Мероприятие опубликовано!</b>\n\n"
                 f"📢 Пост опубликован в канале\n"
                 f"🆔 ID сообщения: {message_id}\n\n"
                 f"Отправьте новое фото для обработки следующего мероприятия.",
            parse_mode="HTML"
        )
    
    async def _handle_cancel_callback(self, chat_id: int, user_id: int) -> None:
        """Обработка отмены через callback."""
        
        command = CancelSessionCommand(admin_id=user_id, chat_id=chat_id)
        await self.cancel_handler.handle(command)
        
        await self.application.bot.send_message(
            chat_id=chat_id,
            text="✅ Сессия отменена.\nОтправьте новое фото для начала."
        )
    
    async def _show_event_editor(self, chat_id: int, session_id: str, user_id: int) -> None:
        """Показывает редактор события с кнопками."""
        
        # Получаем состояние сессии
        query = GetSessionStateQuery(session_id=session_id, admin_id=user_id)
        response = await self.get_state_handler.handle(query)
        
        session = response.session
        if not session.event:
            return
        
        # Формируем текст с данными события (синхронно с send_extraction_result)
        event_text = f"📝 <b>Извлеченные данные мероприятия</b>\n\n"
        event_text += f"🎭 <b>Название:</b> {session.event.title}\n"
        
        if session.event.venue:
            event_text += f"📍 <b>Место:</b> {session.event.venue}\n"
        
        if session.event.address:
            event_text += f"🏠 <b>Адрес:</b> {session.event.address}\n"
        
        if session.event.start_datetime:
            event_text += f"🗓 <b>Дата/время:</b> {session.event.start_datetime.strftime('%d.%m.%Y %H:%M')}\n"
        
        if session.event.end_datetime:
            event_text += f"🕐 <b>До:</b> {session.event.end_datetime.strftime('%d.%m.%Y %H:%M')}\n"
        
        if session.event.price:
            event_text += f"💰 <b>Цена:</b> {session.event.price}\n"
        elif session.event.is_free:
            event_text += f"💰 <b>Вход:</b> Бесплатно\n"
        
        if session.event.description:
            description = session.event.description[:150] + "..." if len(session.event.description) > 150 else session.event.description
            event_text += f"📝 <b>Описание:</b> {description}\n"
        
        if session.event.organizer_contact:
            event_text += f"📞 <b>Контакт:</b> {session.event.organizer_contact}\n"
        
        if session.event.event_types:
            types_str = ", ".join([str(t.value) for t in session.event.event_types])
            event_text += f"🏷 <b>Тип:</b> {types_str}\n"
        
        event_text += f"\n✏️ <i>Проверьте данные и отредактируйте при необходимости</i>"
        
        # Создаем inline кнопки для редактирования
        from telegram import InlineKeyboardButton, InlineKeyboardMarkup
        
        keyboard = [
            [InlineKeyboardButton("✏️ Название", callback_data=f"edit_title_{session_id}"),
             InlineKeyboardButton("📍 Место", callback_data=f"edit_venue_{session_id}")],
            [InlineKeyboardButton("🗓 Начало", callback_data=f"edit_start_datetime_{session_id}"),
             InlineKeyboardButton("🕐 Окончание", callback_data=f"edit_end_datetime_{session_id}")],
            [InlineKeyboardButton("🏠 Адрес", callback_data=f"edit_address_{session_id}"),
             InlineKeyboardButton("💰 Цена", callback_data=f"edit_price_{session_id}")],
            [InlineKeyboardButton("📝 Описание", callback_data=f"edit_description_{session_id}")],
            [InlineKeyboardButton("📞 Контакт", callback_data=f"edit_organizer_contact_{session_id}")],
            [InlineKeyboardButton("👁 Предпросмотр", callback_data=f"preview_{session_id}"),
             InlineKeyboardButton("✅ Опубликовать", callback_data=f"publish_{session_id}")],
            [InlineKeyboardButton("❌ Отменить", callback_data=f"cancel_{session_id}")]
        ]
        
        reply_markup = InlineKeyboardMarkup(keyboard)
        
        await self.application.bot.send_message(
            chat_id=chat_id,
            text=event_text,
            parse_mode="HTML",
            reply_markup=reply_markup
        )
    
    async def _handle_error(self, update: Update, context) -> None:
        """Обработчик ошибок."""
        
        logger.error(f"Exception while handling an update: {context.error}")
        
        # Отправляем сообщение об ошибке пользователю
        if update and update.effective_chat:
            await self.application.bot.send_message(
                chat_id=update.effective_chat.id,
                text="❌ Произошла внутренняя ошибка. Попробуйте позже."
            )
    
    async def start(self) -> None:
        """Запускает бота."""
        logger.info("Starting Telegram Bot...")
        
        # Создаем handlers асинхронно
        await self._setup_handlers()
        
        # Регистрируем Telegram handlers
        self._register_telegram_handlers()
        
        await self.application.initialize()
        await self.application.start()
        await self.application.updater.start_polling()
    
    async def stop(self) -> None:
        """Останавливает бота."""
        logger.info("Stopping Telegram Bot...")
        await self.application.updater.stop()
        await self.application.stop()
        await self.application.shutdown()