"""PostgreSQL repository implementations."""

from typing import Optional, List, Dict, Any
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, delete, update
from sqlalchemy.orm import selectinload
import json
from datetime import datetime

from ...application.interfaces.repositories import (
    EventRepositoryInterface,
    SessionRepositoryInterface,
    AnalyticsRepositoryInterface
)
from ...domain.entities.event import Event
from ...domain.entities.session import Session, SessionState, SessionMessage, LLMExtraction, FieldCorrection
from ...domain.value_objects.event_type import EventType
from .models import EventModel, CompletedSessionModel, AdminActionModel, LLMCallModel


class PostgreSQLEventRepository(EventRepositoryInterface):
    """PostgreSQL реализация репозитория событий."""
    
    def __init__(self, session: AsyncSession):
        self._session = session
    
    async def save(self, event: Event) -> str:
        """Сохраняет событие в базе данных."""
        
        # Конвертируем типы мероприятий в JSON
        event_types_json = [event_type.value for event_type in event.event_types]
        
        event_model = EventModel(
            id=event.id,
            title=event.title,
            venue=event.venue,
            address=event.address,
            start_datetime=event.start_datetime,
            end_datetime=event.end_datetime,
            price=event.price,
            is_free=event.is_free,
            organizer_contact=event.organizer_contact,
            event_url=event.event_url,
            description=event.description,
            age_restriction=event.age_restriction,
            event_types=event_types_json
        )
        
        self._session.add(event_model)
        await self._session.commit()
        return str(event.id)
    
    async def get_by_id(self, event_id: str) -> Optional[Event]:
        """Получает событие по ID."""
        
        result = await self._session.execute(
            select(EventModel).where(EventModel.id == event_id)
        )
        model = result.scalar_one_or_none()
        
        if not model:
            return None
        
        return self._model_to_entity(model)
    
    async def get_recent_events(self, limit: int = 50) -> List[Event]:
        """Получает список недавно опубликованных мероприятий."""
        
        result = await self._session.execute(
            select(EventModel)
            .order_by(EventModel.created_at.desc())
            .limit(limit)
        )
        models = result.scalars().all()
        
        return [self._model_to_entity(model) for model in models]
    
    async def search_by_title(self, title_pattern: str) -> List[Event]:
        """Поиск событий по названию."""
        
        result = await self._session.execute(
            select(EventModel)
            .where(EventModel.title.ilike(f"%{title_pattern}%"))
            .order_by(EventModel.start_datetime.desc())
        )
        models = result.scalars().all()
        
        return [self._model_to_entity(model) for model in models]
    
    def _model_to_entity(self, model: EventModel) -> Event:
        """Конвертирует модель в domain entity."""
        
        # Конвертируем типы мероприятий из JSON
        event_types = []
        if model.event_types:
            event_types = [EventType(type_str) for type_str in model.event_types]
        
        event = Event(
            title=model.title,
            venue=model.venue,
            address=model.address,
            start_datetime=model.start_datetime,
            end_datetime=model.end_datetime,
            price=model.price,
            is_free=model.is_free,
            organizer_contact=model.organizer_contact,
            event_url=model.event_url,
            description=model.description,
            age_restriction=model.age_restriction
        )
        
        # Устанавливаем ID и типы мероприятий
        event.id = model.id
        event.event_types = set(event_types)
        
        return event


class RedisSessionRepository(SessionRepositoryInterface):
    """Redis реализация репозитория сессий с TTL."""
    
    def __init__(self, redis_client):
        self._redis = redis_client
        self._key_prefix = "session:"
    
    async def save(self, session: Session) -> None:
        """Сохраняет сессию в Redis с TTL."""
        
        # Сериализуем сессию в JSON
        session_data = self._serialize_session(session)
        
        # Вычисляем TTL в секундах
        ttl_seconds = int((session.expires_at - datetime.utcnow()).total_seconds())
        ttl_seconds = max(ttl_seconds, 1)  # Минимум 1 секунда
        
        # Сохраняем с TTL
        await self._redis.setex(
            f"{self._key_prefix}{session.id}",
            ttl_seconds,
            json.dumps(session_data, default=str)
        )
    
    async def get_by_id(self, session_id: str) -> Optional[Session]:
        """Получает сессию по ID."""
        
        data = await self._redis.get(f"{self._key_prefix}{session_id}")
        if not data:
            return None
        
        session_data = json.loads(data)
        return self._deserialize_session(session_data)
    
    async def get_by_admin_id(self, admin_id: int) -> List[Session]:
        """Получает все сессии администратора."""
        
        # Ищем по паттерну (не очень эффективно, но для небольшого количества сессий подойдет)
        keys = await self._redis.keys(f"{self._key_prefix}*")
        sessions = []
        
        for key in keys:
            data = await self._redis.get(key)
            if data:
                session_data = json.loads(data)
                if session_data.get('admin_id') == admin_id:
                    sessions.append(self._deserialize_session(session_data))
        
        return sessions
    
    async def delete(self, session_id: str) -> None:
        """Удаляет сессию."""
        await self._redis.delete(f"{self._key_prefix}{session_id}")
    
    def _serialize_session(self, session: Session) -> Dict[str, Any]:
        """Сериализует сессию в словарь."""
        
        # Сериализуем event
        event_data = None
        if session.event:
            event_data = {
                'id': str(session.event.id),
                'title': session.event.title,
                'venue': session.event.venue,
                'address': session.event.address,
                'start_datetime': session.event.start_datetime.isoformat() if session.event.start_datetime else None,
                'end_datetime': session.event.end_datetime.isoformat() if session.event.end_datetime else None,
                'price': session.event.price,
                'is_free': session.event.is_free,
                'organizer_contact': session.event.organizer_contact,
                'event_url': session.event.event_url,
                'description': session.event.description,
                'age_restriction': session.event.age_restriction,
                'event_types': [et.value for et in session.event.event_types]
            }
        
        # Сериализуем message_history
        messages_data = []
        for msg in session.message_history:
            messages_data.append({
                'timestamp': msg.timestamp.isoformat(),
                'message_type': msg.message_type,
                'content': msg.content,
                'message_id': msg.message_id,
                'metadata': msg.metadata
            })
        
        # Сериализуем LLM extractions
        llm_data = []
        for llm in session.llm_extractions:
            llm_data.append({
                'timestamp': llm.timestamp.isoformat(),
                'model_name': llm.model_name,
                'prompt_version': llm.prompt_version,
                'raw_response': llm.raw_response,
                'extracted_fields': llm.extracted_fields,
                'processing_time_seconds': llm.processing_time_seconds,
                'confidence_score': llm.confidence_score
            })
        
        # Сериализуем field corrections
        corrections_data = []
        for correction in session.field_corrections:
            corrections_data.append({
                'field_name': correction.field_name,
                'original_value': correction.original_value,
                'corrected_value': correction.corrected_value,
                'timestamp': correction.timestamp.isoformat()
            })
        
        return {
            'id': session.id,
            'admin_id': session.admin_id,
            'chat_id': session.chat_id,
            'state': session.state.value,
            'event': event_data,
            'original_image_data': session.original_image_data.hex() if session.original_image_data else None,
            'current_editing_field': session.current_editing_field,
            'retry_count': session.retry_count,
            'message_history': messages_data,
            'llm_extractions': llm_data,
            'field_corrections': corrections_data,
            'created_at': session.created_at.isoformat(),
            'updated_at': session.updated_at.isoformat(),
            'completed_at': session.completed_at.isoformat() if session.completed_at else None,
            'expires_at': session.expires_at.isoformat()
        }
    
    def _deserialize_session(self, data: Dict[str, Any]) -> Session:
        """Десериализует сессию из словаря."""
        
        session = Session()
        session.id = data['id']
        session.admin_id = data['admin_id']
        session.chat_id = data['chat_id']
        session.state = SessionState(data['state'])
        session.current_editing_field = data.get('current_editing_field')
        session.retry_count = data.get('retry_count', 0)
        session.created_at = datetime.fromisoformat(data['created_at'])
        session.updated_at = datetime.fromisoformat(data['updated_at'])
        session.completed_at = datetime.fromisoformat(data['completed_at']) if data.get('completed_at') else None
        session.expires_at = datetime.fromisoformat(data['expires_at'])
        
        # Десериализуем original_image_data
        if data.get('original_image_data'):
            session.original_image_data = bytes.fromhex(data['original_image_data'])
        
        # Десериализуем event
        if data.get('event'):
            event_data = data['event']
            event = Event(
                title=event_data['title'],
                venue=event_data['venue'],
                address=event_data.get('address'),
                start_datetime=datetime.fromisoformat(event_data['start_datetime']) if event_data.get('start_datetime') else None,
                end_datetime=datetime.fromisoformat(event_data['end_datetime']) if event_data.get('end_datetime') else None,
                price=event_data.get('price'),
                is_free=event_data.get('is_free', False),
                organizer_contact=event_data.get('organizer_contact'),
                event_url=event_data.get('event_url'),
                description=event_data.get('description'),
                age_restriction=event_data.get('age_restriction')
            )
            event.id = event_data['id']
            
            # Восстанавливаем типы мероприятий
            if event_data.get('event_types'):
                event.event_types = set(EventType(et) for et in event_data['event_types'])
            
            session.event = event
        
        # Десериализуем message_history
        session.message_history = []
        for msg_data in data.get('message_history', []):
            message = SessionMessage(
                timestamp=datetime.fromisoformat(msg_data['timestamp']),
                message_type=msg_data['message_type'],
                content=msg_data['content'],
                message_id=msg_data.get('message_id'),
                metadata=msg_data.get('metadata', {})
            )
            session.message_history.append(message)
        
        # Десериализуем LLM extractions
        session.llm_extractions = []
        for llm_data in data.get('llm_extractions', []):
            llm_extraction = LLMExtraction(
                timestamp=datetime.fromisoformat(llm_data['timestamp']),
                model_name=llm_data['model_name'],
                prompt_version=llm_data['prompt_version'],
                raw_response=llm_data['raw_response'],
                extracted_fields=llm_data['extracted_fields'],
                processing_time_seconds=llm_data['processing_time_seconds'],
                confidence_score=llm_data.get('confidence_score')
            )
            session.llm_extractions.append(llm_extraction)
        
        # Десериализуем field corrections
        session.field_corrections = []
        for correction_data in data.get('field_corrections', []):
            correction = FieldCorrection(
                field_name=correction_data['field_name'],
                original_value=correction_data['original_value'],
                corrected_value=correction_data['corrected_value'],
                timestamp=datetime.fromisoformat(correction_data['timestamp'])
            )
            session.field_corrections.append(correction)
        
        return session


class PostgreSQLAnalyticsRepository(AnalyticsRepositoryInterface):
    """PostgreSQL реализация репозитория аналитики."""
    
    def __init__(self, session: AsyncSession):
        self._session = session
    
    async def save_completed_session(self, session: Session) -> None:
        """Сохраняет завершенную сессию для аналитики."""
        
        # Подготавливаем данные для JSON полей
        message_history_json = []
        for msg in session.message_history:
            message_history_json.append({
                'timestamp': msg.timestamp.isoformat(),
                'message_type': msg.message_type,
                'content': msg.content,
                'message_id': msg.message_id,
                'metadata': msg.metadata
            })
        
        llm_extractions_json = []
        for llm in session.llm_extractions:
            llm_extractions_json.append({
                'timestamp': llm.timestamp.isoformat(),
                'model_name': llm.model_name,
                'prompt_version': llm.prompt_version,
                'raw_response': llm.raw_response,
                'extracted_fields': llm.extracted_fields,
                'processing_time_seconds': llm.processing_time_seconds,
                'confidence_score': llm.confidence_score
            })
        
        field_corrections_json = []
        for correction in session.field_corrections:
            field_corrections_json.append({
                'field_name': correction.field_name,
                'original_value': str(correction.original_value),
                'corrected_value': str(correction.corrected_value),
                'timestamp': correction.timestamp.isoformat()
            })
        
        # Финальные данные мероприятия
        final_event_data = None
        if session.event:
            final_event_data = {
                'title': session.event.title,
                'venue': session.event.venue,
                'address': session.event.address,
                'start_datetime': session.event.start_datetime.isoformat() if session.event.start_datetime else None,
                'end_datetime': session.event.end_datetime.isoformat() if session.event.end_datetime else None,
                'price': session.event.price,
                'is_free': session.event.is_free,
                'organizer_contact': session.event.organizer_contact,
                'event_url': session.event.event_url,
                'description': session.event.description,
                'age_restriction': session.event.age_restriction,
                'event_types': [et.value for et in session.event.event_types]
            }
        
        # Вычисляем длительность сессии
        total_duration = None
        if session.completed_at:
            total_duration = (session.completed_at - session.created_at).total_seconds()
        
        # Определяем ID события (если было опубликовано)
        event_id = None
        if session.event and session.state == SessionState.PUBLISHED:
            event_id = session.event.id
        
        completed_session = CompletedSessionModel(
            id=session.id,
            admin_id=session.admin_id,
            chat_id=session.chat_id,
            final_state=session.state.value,
            event_id=event_id,
            created_at=session.created_at,
            completed_at=session.completed_at or datetime.utcnow(),
            total_duration_seconds=total_duration,
            message_count=len(session.message_history),
            llm_extractions_count=len(session.llm_extractions),
            field_corrections_count=len(session.field_corrections),
            retry_count=session.retry_count,
            message_history=message_history_json,
            llm_extractions=llm_extractions_json,
            field_corrections=field_corrections_json,
            final_event_data=final_event_data,
            corrected_fields=[fc.field_name for fc in session.field_corrections]
        )
        
        self._session.add(completed_session)
        await self._session.commit()
    
    async def log_admin_action(self, admin_id: int, action_type: str, session_id: Optional[str] = None, details: Optional[Dict[str, Any]] = None) -> None:
        """Логирует действие администратора."""
        
        admin_action = AdminActionModel(
            admin_id=admin_id,
            action_type=action_type,
            session_id=session_id,
            action_details=details or {}
        )
        
        self._session.add(admin_action)
        await self._session.commit()
    
    async def log_llm_call(self, session_id: str, model_name: str, success: bool, processing_time: float, tokens_used: Optional[int] = None, confidence_score: Optional[float] = None, input_data: Optional[Dict] = None, output_data: Optional[Dict] = None, error_message: Optional[str] = None) -> None:
        """Логирует вызов LLM."""
        
        llm_call = LLMCallModel(
            session_id=session_id,
            model_name=model_name,
            success=success,
            processing_time_seconds=processing_time,
            tokens_used=tokens_used,
            confidence_score=confidence_score,
            input_data=input_data or {},
            output_data=output_data or {},
            error_message=error_message
        )
        
        self._session.add(llm_call)
        await self._session.commit()
    
    async def get_admin_stats(self, admin_id: int, days: int = 30) -> Dict[str, Any]:
        """Получает статистику администратора за период."""
        
        # Получаем завершенные сессии за период
        from sqlalchemy import func
        from datetime import timedelta
        
        since_date = datetime.utcnow() - timedelta(days=days)
        
        result = await self._session.execute(
            select(CompletedSessionModel)
            .where(
                CompletedSessionModel.admin_id == admin_id,
                CompletedSessionModel.completed_at >= since_date
            )
        )
        sessions = result.scalars().all()
        
        # Считаем статистику
        total_sessions = len(sessions)
        published_sessions = len([s for s in sessions if s.final_state == SessionState.PUBLISHED.value])
        cancelled_sessions = len([s for s in sessions if s.final_state == SessionState.CANCELLED.value])
        expired_sessions = len([s for s in sessions if s.final_state == SessionState.EXPIRED.value])
        
        avg_duration = 0
        if sessions:
            durations = [s.total_duration_seconds for s in sessions if s.total_duration_seconds]
            if durations:
                avg_duration = sum(durations) / len(durations)
        
        total_corrections = sum(s.field_corrections_count for s in sessions)
        total_retries = sum(s.retry_count for s in sessions)
        
        return {
            'admin_id': admin_id,
            'period_days': days,
            'total_sessions': total_sessions,
            'published_sessions': published_sessions,
            'cancelled_sessions': cancelled_sessions,
            'expired_sessions': expired_sessions,
            'success_rate': published_sessions / total_sessions if total_sessions > 0 else 0,
            'avg_session_duration_seconds': avg_duration,
            'total_field_corrections': total_corrections,
            'total_retries': total_retries
        }
    
    async def get_system_stats(self, days: int = 30) -> Dict[str, Any]:
        """Получает системную статистику за период."""
        
        from sqlalchemy import func
        from datetime import timedelta
        
        since_date = datetime.utcnow() - timedelta(days=days)
        
        # Статистика сессий
        session_result = await self._session.execute(
            select(func.count(CompletedSessionModel.id))
            .where(CompletedSessionModel.completed_at >= since_date)
        )
        total_sessions = session_result.scalar()
        
        # Статистика LLM вызовов
        llm_result = await self._session.execute(
            select(
                func.count(LLMCallModel.id).label('total_calls'),
                func.sum(func.case((LLMCallModel.success == True, 1), else_=0)).label('successful_calls'),
                func.avg(LLMCallModel.processing_time_seconds).label('avg_processing_time')
            )
            .where(LLMCallModel.timestamp >= since_date)
        )
        llm_stats = llm_result.first()
        
        # Статистика по моделям
        model_result = await self._session.execute(
            select(
                LLMCallModel.model_name,
                func.count(LLMCallModel.id).label('count'),
                func.avg(LLMCallModel.processing_time_seconds).label('avg_time')
            )
            .where(LLMCallModel.timestamp >= since_date)
            .group_by(LLMCallModel.model_name)
        )
        model_stats = model_result.all()
        
        return {
            'period_days': days,
            'total_sessions': total_sessions,
            'llm_total_calls': llm_stats.total_calls or 0,
            'llm_successful_calls': llm_stats.successful_calls or 0,
            'llm_success_rate': (llm_stats.successful_calls or 0) / (llm_stats.total_calls or 1),
            'llm_avg_processing_time': llm_stats.avg_processing_time or 0,
            'model_stats': [
                {
                    'model_name': stat.model_name,
                    'call_count': stat.count,
                    'avg_processing_time': stat.avg_time
                }
                for stat in model_stats
            ]
        }