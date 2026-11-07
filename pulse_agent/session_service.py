"""
Session service for ADK 2.0.

Provides durable Firestore-backed session storage for multi-worker / Cloud Run deployments,
with automatic fallback to a shared InMemorySessionService when Firestore is not enabled.
"""

import os
import time
import uuid
import logging
from typing import Optional, Any
from google.adk.sessions import BaseSessionService, Session, InMemorySessionService
from google.adk.sessions.base_session_service import ListSessionsResponse, GetSessionConfig
from google.adk.events import Event

logger = logging.getLogger(__name__)


class FirestoreSessionService(BaseSessionService):
    """
    Persistent ADK SessionService backed by Google Cloud Firestore.
    Stores multi-turn conversations and event state in the 'adk_sessions' collection.
    """

    def __init__(self, db=None) -> None:
        if db is None:
            from pulse_agent.firestore_client import FirestoreClient
            fc = FirestoreClient()
            self.db = fc.db
        else:
            self.db = db
        self.collection = self.db.collection("adk_sessions")
        logger.info("Initialized FirestoreSessionService (collection: adk_sessions)")

    async def create_session(
        self,
        *,
        app_name: str,
        user_id: str,
        state: Optional[dict[str, Any]] = None,
        session_id: Optional[str] = None,
    ) -> Session:
        sid = session_id.strip() if session_id and session_id.strip() else str(uuid.uuid4())
        session = Session(
            app_name=app_name,
            user_id=user_id,
            id=sid,
            state=state or {},
            events=[],
            last_update_time=time.time(),
        )
        self.collection.document(sid).set(session.model_dump(mode="json", exclude_none=True))
        logger.debug(f"Created Firestore session {sid} for user {user_id}")
        return session

    async def get_session(
        self,
        *,
        app_name: str,
        user_id: str,
        session_id: str,
        config: Optional[GetSessionConfig] = None,
    ) -> Optional[Session]:
        doc = self.collection.document(session_id).get()
        if not doc.exists:
            return None
        data = doc.to_dict()
        session = Session.model_validate(data)

        if config:
            if config.num_recent_events is not None:
                if config.num_recent_events == 0:
                    session.events = []
                else:
                    session.events = session.events[-config.num_recent_events:]
            if config.after_timestamp:
                i = len(session.events) - 1
                while i >= 0:
                    if session.events[i].timestamp < config.after_timestamp:
                        break
                    i -= 1
                if i >= 0:
                    session.events = session.events[i + 1:]

        return session

    async def list_sessions(
        self, *, app_name: str, user_id: Optional[str] = None
    ) -> ListSessionsResponse:
        query = self.collection.where("app_name", "==", app_name)
        if user_id is not None:
            query = query.where("user_id", "==", user_id)
        docs = query.stream()
        sessions = [Session.model_validate(doc.to_dict()) for doc in docs]
        return ListSessionsResponse(sessions=sessions)

    async def delete_session(
        self, *, app_name: str, user_id: str, session_id: str
    ) -> None:
        self.collection.document(session_id).delete()
        logger.info(f"Deleted Firestore session {session_id}")

    async def append_event(self, session: Session, event: Event) -> Event:
        await super().append_event(session=session, event=event)
        session.last_update_time = event.timestamp
        self.collection.document(session.id).set(
            session.model_dump(mode="json", exclude_none=True)
        )
        return event


# Singleton session service instance
_global_session_service: Optional[BaseSessionService] = None


def get_session_service() -> BaseSessionService:
    """
    Get the application-wide session service.
    Uses FirestoreSessionService if USE_FIRESTORE is 'true' and Firestore is configured,
    else falls back to a shared InMemorySessionService.
    """
    global _global_session_service
    if _global_session_service is not None:
        return _global_session_service

    if os.getenv("USE_FIRESTORE") == "true":
        try:
            from pulse_agent.firestore_client import get_firestore_client
            fc = get_firestore_client()
            if fc and getattr(fc, "db", None) is not None:
                _global_session_service = FirestoreSessionService(db=fc.db)
                logger.info("Using Firestore-backed session service for ADK")
                return _global_session_service
            else:
                logger.warning("Firestore client unavailable; falling back to InMemorySessionService.")
        except Exception as e:
            logger.warning(
                f"Failed to initialize FirestoreSessionService: {e}. Falling back to InMemorySessionService."
            )

    logger.info("Using shared InMemorySessionService for ADK")
    _global_session_service = InMemorySessionService()
    return _global_session_service

