from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional, Set, List
from uuid import UUID, uuid4

from ..value_objects.event_type import EventType
from ..value_objects.calendar_data import CalendarData


@dataclass
class Event:
    """
    Domain entity для мероприятия.
    Содержит бизнес-правила и валидацию.
    """
    
    # Обязательные поля
    id: UUID = field(default_factory=uuid4)
    title: str = ""
    event_types: Set[EventType] = field(default_factory=set)
    
    # Дата и время
    start_datetime: Optional[datetime] = None
    end_datetime: Optional[datetime] = None
    
    # Место проведения
    venue: str = ""
    address: str = ""
    
    # Финансовая информация
    price: Optional[str] = None
    is_free: bool = False
    
    # Контактная информация
    organizer_contact: str = ""
    event_url: Optional[str] = None
    
    # Дополнительная информация
    description: str = ""
    age_restriction: Optional[str] = None
    
    # Метаданные
    created_at: datetime = field(default_factory=datetime.utcnow)
    updated_at: datetime = field(default_factory=datetime.utcnow)
    
    def add_event_type(self, event_type: EventType) -> None:
        """Добавляет тип мероприятия."""
        self.event_types.add(event_type)
        self.updated_at = datetime.utcnow()
    
    def remove_event_type(self, event_type: EventType) -> None:
        """Удаляет тип мероприятия."""
        self.event_types.discard(event_type)
        self.updated_at = datetime.utcnow()
    
    @property
    def primary_event_type(self) -> EventType:
        """Основная категория мероприятия для сортировки."""
        if not self.event_types:
            return EventType.OTHER
        # Возвращаем первый по алфавиту для консистентности
        return min(self.event_types, key=lambda x: x.value)
    
    @property
    def emojis(self) -> str:
        """Эмодзи всех категорий мероприятия."""
        if not self.event_types:
            return EventType.OTHER.emoji
        # Сортируем для консистентности отображения
        sorted_types = sorted(self.event_types, key=lambda x: x.value)
        return "".join(et.emoji for et in sorted_types)
    
    def is_valid_basic(self) -> bool:
        """Базовая валидация мероприятия."""
        return bool(
            self.title.strip() and 
            self.start_datetime and 
            self.venue.strip()
        )
    
    def get_calendar_data(self) -> CalendarData:
        """Создает CalendarData для интеграции с Google Calendar."""
        full_description = []
        
        if self.description:
            full_description.append(self.description)
        
        if self.price and not self.is_free:
            full_description.append(f"Цена: {self.price}")
        elif self.is_free:
            full_description.append("Вход свободный")
            
        if self.organizer_contact:
            full_description.append(f"Контакты: {self.organizer_contact}")
            
        if self.event_url:
            full_description.append(f"Подробнее: {self.event_url}")
        
        location = self.venue
        if self.address:
            location = f"{self.venue}, {self.address}"
        
        return CalendarData(
            title=self.title,
            start_datetime=self.start_datetime,
            end_datetime=self.end_datetime,
            location=location,
            description="\n".join(full_description) if full_description else None
        )
    
    def validate_for_calendar(self) -> bool:
        """Проверяет готовность мероприятия для создания календарного события."""
        try:
            calendar_data = self.get_calendar_data()
            return calendar_data.is_valid_for_google_calendar()
        except Exception:
            return False
    
    def get_missing_calendar_fields(self) -> List[str]:
        """Возвращает список полей, необходимых для календарной интеграции."""
        try:
            calendar_data = self.get_calendar_data()
            return calendar_data.missing_fields()
        except Exception:
            return ["ошибка при проверке полей"]
    
    def update_field(self, field_name: str, value: any) -> None:
        """Обновляет поле мероприятия с валидацией."""
        if not hasattr(self, field_name):
            raise ValueError(f"Поле '{field_name}' не существует")
        
        # Специальная обработка для некоторых полей
        if field_name == "is_free" and value:
            self.price = None
        
        setattr(self, field_name, value)
        self.updated_at = datetime.utcnow()
    
    def get_display_price(self) -> str:
        """Возвращает отображаемую цену."""
        if self.is_free:
            return "Бесплатно"
        elif self.price:
            return self.price
        else:
            return "Цена не указана"