from enum import Enum


class EventType(Enum):
    """Типы мероприятий для категоризации."""
    
    CONCERT = "концерт"
    EXHIBITION = "выставка"
    LECTURE = "лекция"
    THEATER = "спектакль"
    WORKSHOP = "мастер-класс"
    CONFERENCE = "конференция"
    FESTIVAL = "фестиваль"
    SPORTS = "спортивное мероприятие"
    DANCE = "танцы"
    FILM = "кино"
    ART = "искусство"
    FOOD = "еда"
    NETWORKING = "нетворкинг"
    OTHER = "другое"
    
    @property
    def emoji(self) -> str:
        """Эмодзи для типа мероприятия."""
        emoji_map = {
            self.CONCERT: "🎵",
            self.EXHIBITION: "🖼️",
            self.LECTURE: "📚",
            self.THEATER: "🎭",
            self.WORKSHOP: "🔨",
            self.CONFERENCE: "💼",
            self.FESTIVAL: "🎪",
            self.SPORTS: "⚽",
            self.DANCE: "💃",
            self.FILM: "🎬",
            self.ART: "🎨",
            self.FOOD: "🍽️",
            self.NETWORKING: "🤝",
            self.OTHER: "📅"
        }
        return emoji_map.get(self, "📅")