from dataclasses import dataclass
from datetime import datetime
from typing import Optional, List
from urllib.parse import quote


@dataclass
class CalendarData:
    """Value Object для данных Google Calendar."""
    
    title: str
    start_datetime: datetime
    end_datetime: Optional[datetime]
    location: Optional[str]
    description: Optional[str]
    
    def is_valid_for_google_calendar(self) -> bool:
        """Проверяет наличие всех обязательных полей для Google Calendar."""
        return bool(
            self.title and 
            self.start_datetime and 
            len(self.title.strip()) > 0
        )
    
    def generate_google_calendar_url(self) -> str:
        """Генерирует URL для добавления события в Google Calendar."""
        if not self.is_valid_for_google_calendar():
            raise ValueError("Недостаточно данных для создания Google Calendar URL")
        
        base_url = "https://calendar.google.com/calendar/render"
        action = "action=TEMPLATE"
        
        # Форматирование времени для Google Calendar (UTC)
        start_time = self.start_datetime.strftime("%Y%m%dT%H%M%SZ")
        
        # Если есть время окончания, используем его, иначе +2 часа по умолчанию
        if self.end_datetime:
            end_time = self.end_datetime.strftime("%Y%m%dT%H%M%SZ")
        else:
            import datetime as dt
            end_dt = self.start_datetime + dt.timedelta(hours=2)
            end_time = end_dt.strftime("%Y%m%dT%H%M%SZ")
        
        dates = f"dates={start_time}/{end_time}"
        text = f"text={quote(self.title)}"
        
        params = [action, dates, text]
        
        if self.location:
            location = f"location={quote(self.location)}"
            params.append(location)
            
        if self.description:
            details = f"details={quote(self.description)}"
            params.append(details)
        
        return f"{base_url}?{'&'.join(params)}"
    
    def missing_fields(self) -> List[str]:
        """Возвращает список недостающих полей для полноценного календарного события."""
        missing = []
        
        if not self.title or not self.title.strip():
            missing.append("название мероприятия")
        if not self.start_datetime:
            missing.append("дата и время начала")
        if not self.location:
            missing.append("место проведения")
        if not self.end_datetime:
            missing.append("время окончания (будет использовано +2 часа)")
            
        return missing