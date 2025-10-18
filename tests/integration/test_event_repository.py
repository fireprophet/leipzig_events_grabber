"""Integration tests for EventRepository with PostgreSQL."""

import pytest
from datetime import datetime, timezone
from uuid import uuid4

from src.domain.entities.event import Event
from src.domain.value_objects.event_type import EventType
from src.application.interfaces.repositories import EventRepositoryInterface


@pytest.mark.asyncio
class TestEventRepositoryIntegration:
    """Интеграционные тесты для EventRepository с реальной PostgreSQL."""
    
    async def test_save_and_get_by_id(self, event_repository: EventRepositoryInterface):
        """Тест сохранения и получения события по ID."""
        # Arrange
        event = Event(
            title="Концерт в филармонии",
            description="Классическая музыка",
            start_datetime=datetime(2024, 12, 15, 19, 0, tzinfo=timezone.utc),
            end_datetime=datetime(2024, 12, 15, 21, 30, tzinfo=timezone.utc),
            venue="Gewandhaus Leipzig",
            address="Augustusplatz 8",
            event_types={EventType.CONCERT},
            price="15-45 EUR",
            is_free=False,
            organizer_contact="info@gewandhaus.de",
            event_url="https://www.gewandhaus.de/konzerte"
        )
        
        # Act - сохраняем событие
        await event_repository.save(event)
        
        # Act - получаем событие по ID
        retrieved_event = await event_repository.get_by_id(event.id)
        
        # Assert
        assert retrieved_event is not None
        assert retrieved_event.id == event.id
        assert retrieved_event.title == "Концерт в филармонии"
        assert retrieved_event.description == "Классическая музыка"
        assert retrieved_event.venue == "Gewandhaus Leipzig"
        assert retrieved_event.address == "Augustusplatz 8"
        assert retrieved_event.event_types == {EventType.CONCERT}
        assert retrieved_event.price == "15-45 EUR"
        assert retrieved_event.is_free is False
        assert retrieved_event.organizer_contact == "info@gewandhaus.de"
        assert retrieved_event.event_url == "https://www.gewandhaus.de/konzerte"
    
    async def test_get_by_nonexistent_id(self, event_repository: EventRepositoryInterface):
        """Тест получения несуществующего события."""
        # Arrange
        nonexistent_id = uuid4()
        
        # Act
        result = await event_repository.get_by_id(nonexistent_id)
        
        # Assert
        assert result is None
    
    async def test_save_minimal_event(self, event_repository: EventRepositoryInterface):
        """Тест сохранения минимального события (только обязательные поля)."""
        # Arrange
        event = Event(
            title="Простое мероприятие",
            start_datetime=datetime(2024, 12, 20, 10, 0, tzinfo=timezone.utc),
            event_types={EventType.OTHER}
        )
        
        # Act
        await event_repository.save(event)
        retrieved_event = await event_repository.get_by_id(event.id)
        
        # Assert
        assert retrieved_event is not None
        assert retrieved_event.title == "Простое мероприятие"
        assert retrieved_event.event_types == {EventType.OTHER}
        assert retrieved_event.description == ""
        assert retrieved_event.venue == ""
        assert retrieved_event.address == ""
        assert retrieved_event.price is None
        assert retrieved_event.is_free is False
    
    async def test_save_event_with_multiple_types(self, event_repository: EventRepositoryInterface):
        """Тест сохранения события с несколькими типами."""
        # Arrange
        event = Event(
            title="Художественная выставка с лекцией",
            start_datetime=datetime(2024, 12, 21, 14, 0, tzinfo=timezone.utc),
            event_types={EventType.EXHIBITION, EventType.LECTURE, EventType.ART}
        )
        
        # Act
        await event_repository.save(event)
        retrieved_event = await event_repository.get_by_id(event.id)
        
        # Assert
        assert retrieved_event is not None
        assert retrieved_event.event_types == {EventType.EXHIBITION, EventType.LECTURE, EventType.ART}
    
    
    async def test_save_event_with_special_characters(self, event_repository: EventRepositoryInterface):
        """Тест сохранения события со специальными символами и unicode."""
        # Arrange
        event = Event(
            title="Фестиваль «Классика & Джаз» 🎵",
            description="Описание с эмодзи 🎭 и спец. символами: @#$%^&*()",
            start_datetime=datetime(2024, 12, 23, 18, 0, tzinfo=timezone.utc),
            venue="Café «Культура»",
            address="Straße der Nationen 123äöü",
            organizer_contact="контакт@example.com"
        )
        
        # Act
        await event_repository.save(event)
        retrieved_event = await event_repository.get_by_id(event.id)
        
        # Assert
        assert retrieved_event is not None
        assert retrieved_event.title == "Фестиваль «Классика & Джаз» 🎵"
        assert retrieved_event.description == "Описание с эмодзи 🎭 и спец. символами: @#$%^&*()"
        assert retrieved_event.venue == "Café «Культура»"
        assert retrieved_event.address == "Straße der Nationen 123äöü"
        assert retrieved_event.organizer_contact == "контакт@example.com"
    
    async def test_save_multiple_events(self, event_repository: EventRepositoryInterface):
        """Тест сохранения нескольких событий."""
        # Arrange
        events = [
            Event(
                title=f"Событие {i}", 
                start_datetime=datetime(2024, 12, 24 + i, 12, 0, tzinfo=timezone.utc),
                event_types={EventType.OTHER}
            )
            for i in range(5)
        ]
        
        # Act - сохраняем все события
        for event in events:
            await event_repository.save(event)
        
        # Assert - проверяем что все сохранились
        for event in events:
            retrieved = await event_repository.get_by_id(event.id)
            assert retrieved is not None
            assert retrieved.title == event.title
    
    async def test_datetime_handling(self, event_repository: EventRepositoryInterface):
        """Тест корректной обработки datetime с timezone."""
        # Arrange
        start_time = datetime(2024, 12, 15, 19, 30, 45, 123456, tzinfo=timezone.utc)
        end_time = datetime(2024, 12, 15, 22, 15, 30, 654321, tzinfo=timezone.utc)
        
        event = Event(
            title="Событие с точным временем",
            start_datetime=start_time,
            end_datetime=end_time
        )
        
        # Act
        await event_repository.save(event)
        retrieved_event = await event_repository.get_by_id(event.id)
        
        # Assert
        assert retrieved_event is not None
        assert retrieved_event.start_datetime == start_time
        assert retrieved_event.end_datetime == end_time