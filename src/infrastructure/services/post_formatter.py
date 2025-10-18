"""Post formatter service implementation."""

import logging
from typing import Optional
from datetime import datetime
from urllib.parse import quote

from ...application.interfaces.services import PostFormatterServiceInterface
from ...domain.entities.event import Event

logger = logging.getLogger(__name__)


class TelegramPostFormatter(PostFormatterServiceInterface):
    """Форматтер постов для Telegram каналов."""
    
    def __init__(self, timezone_name: str = "Europe/Berlin"):
        self.timezone_name = timezone_name
    
    def format_event_preview(self, event: Event) -> str:
        """Форматирует предпросмотр мероприятия для администратора."""
        
        # Эмодзи для типов мероприятий
        type_emojis = []
        for event_type in event.event_types:
            type_emojis.append(event_type.emoji)
        
        emoji_string = "".join(type_emojis) if type_emojis else "📅"
        
        # Форматируем основную информацию
        lines = [
            f"{emoji_string} <b>{event.title}</b>",
            "",
            f"📍 <b>Место:</b> {event.venue}"
        ]
        
        # Добавляем адрес если есть
        if event.address:
            lines.append(f"🏠 <b>Адрес:</b> {event.address}")
        
        # Форматируем дату и время
        if event.start_datetime:
            date_str = event.start_datetime.strftime("%d.%m.%Y")
            time_str = event.start_datetime.strftime("%H:%M")
            lines.append(f"🗓 <b>Дата:</b> {date_str}")
            lines.append(f"🕐 <b>Время:</b> {time_str}")
            
            # Добавляем время окончания если есть
            if event.end_datetime:
                end_time_str = event.end_datetime.strftime("%H:%M")
                lines[-1] += f" - {end_time_str}"
        
        # Добавляем цену
        if event.is_free:
            lines.append("💰 <b>Вход:</b> Бесплатно")
        elif event.price:
            lines.append(f"💰 <b>Цена:</b> {event.price}")
        
        # Добавляем описание если есть
        if event.description:
            lines.append("")
            lines.append(f"📝 <b>Описание:</b> {event.description}")
        
        # Добавляем возрастные ограничения
        if event.age_restriction:
            lines.append(f"🔞 <b>Возраст:</b> {event.age_restriction}")
        
        # Добавляем контакты организатора
        if event.organizer_contact:
            lines.append(f"📞 <b>Контакты:</b> {event.organizer_contact}")
        
        # Добавляем ссылку на мероприятие
        if event.event_url:
            lines.append(f"🌐 <b>Сайт:</b> {event.event_url}")
        
        # Добавляем ссылку на календарь
        calendar_url = self._generate_google_calendar_url(event)
        if calendar_url:
            lines.append("")
            lines.append(f"📅 <a href=\"{calendar_url}\">Добавить в Google Calendar</a>")
        
        return "\n".join(lines)
    
    def format_event_post(self, event: Event) -> str:
        """Форматирует финальный пост для публикации в канале."""
        
        # Используем тот же форматтер что и для preview
        # В будущем можно добавить отличия для финальной публикации
        return self.format_event_preview(event)
    
    def _generate_google_calendar_url(self, event: Event) -> Optional[str]:
        """Генерирует URL для добавления мероприятия в Google Calendar."""
        
        if not event.start_datetime or not event.title or not event.venue:
            return None
        
        try:
            # Базовые параметры
            title = quote(event.title)
            location = quote(f"{event.venue}" + (f", {event.address}" if event.address else ""))
            
            # Форматируем даты
            start_date = event.start_datetime.strftime("%Y%m%dT%H%M%S")
            
            if event.end_datetime:
                end_date = event.end_datetime.strftime("%Y%m%dT%H%M%S")
            else:
                # Если время окончания не указано, делаем мероприятие длительностью 2 часа
                from datetime import timedelta
                end_dt = event.start_datetime + timedelta(hours=2)
                end_date = end_dt.strftime("%Y%m%dT%H%M%S")
            
            # Описание для календаря
            description_parts = []
            if event.description:
                description_parts.append(event.description)
            
            if event.price and not event.is_free:
                description_parts.append(f"Цена: {event.price}")
            elif event.is_free:
                description_parts.append("Бесплатно")
            
            if event.organizer_contact:
                description_parts.append(f"Контакты: {event.organizer_contact}")
            
            if event.event_url:
                description_parts.append(f"Сайт: {event.event_url}")
            
            description = quote("\n".join(description_parts))
            
            # Собираем URL
            url = (
                f"https://calendar.google.com/calendar/render"
                f"?action=TEMPLATE"
                f"&text={title}"
                f"&dates={start_date}/{end_date}"
                f"&location={location}"
                f"&details={description}"
            )
            
            return url
            
        except Exception as e:
            logger.warning(f"Failed to generate Google Calendar URL: {e}")
            return None
    
    def format_session_cancelled_notification(self, session_summary: str) -> str:
        """Форматирует уведомление об отмене сессии."""
        
        return (
            "❌ <b>Предыдущая сессия отменена</b>\n\n"
            "Начинаем новое извлечение данных о мероприятии."
        )
    
    def format_extraction_success(self, event: Event, retry_count: int = 0) -> str:
        """Форматирует сообщение об успешном извлечении данных."""
        
        retry_text = f" (попытка #{retry_count + 1})" if retry_count > 0 else ""
        
        return (
            f"✅ <b>Данные извлечены{retry_text}</b>\n\n"
            f"Найдено мероприятие: <b>{event.title}</b>\n"
            f"Место: {event.venue}\n\n"
            "Проверьте данные и при необходимости отредактируйте поля."
        )
    
    def format_extraction_error(self, error_message: str, retry_count: int, max_retries: int) -> str:
        """Форматирует сообщение об ошибке извлечения."""
        
        if retry_count < max_retries:
            return (
                f"⚠️ <b>Ошибка извлечения данных</b>\n\n"
                f"Попытка {retry_count + 1} из {max_retries} не удалась.\n"
                f"Повторяем попытку...\n\n"
                f"<i>Ошибка: {error_message}</i>"
            )
        else:
            return (
                f"❌ <b>Не удалось извлечь данные</b>\n\n"
                f"Все {max_retries} попыток завершились ошибкой.\n"
                f"Попробуйте отправить другое изображение.\n\n"
                f"<i>Последняя ошибка: {error_message}</i>"
            )
    
    def format_field_updated(self, field_name: str, old_value: str, new_value: str) -> str:
        """Форматирует сообщение об обновлении поля."""
        
        field_names = {
            "title": "Название",
            "venue": "Место проведения",
            "address": "Адрес",
            "start_datetime": "Дата и время начала",
            "end_datetime": "Время окончания",
            "price": "Цена",
            "is_free": "Бесплатное",
            "organizer_contact": "Контакты организатора",
            "event_url": "Ссылка на мероприятие",
            "description": "Описание",
            "age_restriction": "Возрастные ограничения",
            "event_types": "Типы мероприятия"
        }
        
        display_name = field_names.get(field_name, field_name)
        
        return (
            f"✏️ <b>Поле обновлено</b>\n\n"
            f"<b>{display_name}:</b>\n"
            f"Было: <i>{old_value}</i>\n"
            f"Стало: <b>{new_value}</b>"
        )
    
    def format_publishing_success(self, event: Event, message_id: int) -> str:
        """Форматирует сообщение об успешной публикации."""
        
        return (
            f"🎉 <b>Мероприятие опубликовано!</b>\n\n"
            f"<b>{event.title}</b> успешно опубликовано в канале.\n\n"
            f"ID сообщения: {message_id}"
        )
    
    def format_missing_fields_warning(self, missing_fields: list) -> str:
        """Форматирует предупреждение о недостающих полях."""
        
        field_names = {
            "дата и время начала": "📅",
            "место проведения": "📍",
            "название": "📝"
        }
        
        formatted_fields = []
        for field in missing_fields:
            emoji = field_names.get(field, "❓")
            formatted_fields.append(f"{emoji} {field}")
        
        return (
            f"⚠️ <b>Внимание!</b>\n\n"
            f"Для добавления в календарь нужны следующие поля:\n\n"
            + "\n".join(formatted_fields) +
            "\n\nВы можете опубликовать мероприятие и без этих полей, "
            "но ссылка на календарь будет недоступна."
        )