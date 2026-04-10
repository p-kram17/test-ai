from __future__ import annotations

import json
from contextlib import contextmanager
from dataclasses import asdict
from threading import Lock
from typing import Iterator, Protocol

from app.core.errors import SessionNotFoundError, SessionStoreError
from app.core.flow import LessonSession, LessonStage


class SessionStore(Protocol):
    def create_session(self, session: LessonSession) -> None:
        ...

    def get_session(self, session_id: str) -> LessonSession:
        ...

    def save_session(self, session: LessonSession) -> None:
        ...

    def delete_session(self, session_id: str) -> None:
        ...

    def is_healthy(self) -> bool:
        ...

    @contextmanager
    def session_lock(self, session_id: str) -> Iterator[None]:
        ...


class InMemorySessionStore:
    def __init__(self) -> None:
        self._sessions: dict[str, LessonSession] = {}
        self._locks: dict[str, Lock] = {}
        self._registry_lock = Lock()

    def create_session(self, session: LessonSession) -> None:
        with self._registry_lock:
            self._sessions[session.session_id] = session
            self._locks[session.session_id] = Lock()

    def get_session(self, session_id: str) -> LessonSession:
        with self._registry_lock:
            session = self._sessions.get(session_id)

        if not session:
            raise SessionNotFoundError("Session not found")

        return session

    def save_session(self, session: LessonSession) -> None:
        with self._registry_lock:
            if session.session_id not in self._sessions:
                raise SessionNotFoundError("Session not found")
            self._sessions[session.session_id] = session

    def delete_session(self, session_id: str) -> None:
        with self._registry_lock:
            session = self._sessions.pop(session_id, None)
            self._locks.pop(session_id, None)

        if session is None:
            raise SessionNotFoundError("Session not found")

    def is_healthy(self) -> bool:
        return True

    @contextmanager
    def session_lock(self, session_id: str) -> Iterator[None]:
        with self._registry_lock:
            lock = self._locks.get(session_id)

        if not lock:
            raise SessionNotFoundError("Session not found")

        with lock:
            yield


class RedisSessionStore:
    def __init__(
        self,
        redis_url: str,
        key_prefix: str = "charlie:lesson:session",
        session_ttl_seconds: int | None = None,
    ) -> None:
        try:
            from redis import Redis
        except ImportError as exc:  # pragma: no cover
            raise SessionStoreError("redis package is not installed") from exc

        self._client = Redis.from_url(redis_url, decode_responses=True)
        self._key_prefix = key_prefix
        self._session_ttl_seconds = session_ttl_seconds

    def create_session(self, session: LessonSession) -> None:
        self._save_json(session)

    def get_session(self, session_id: str) -> LessonSession:
        try:
            payload = self._client.get(self._session_key(session_id))
        except Exception as exc:
            raise SessionStoreError("Redis read failed") from exc
        if payload is None:
            raise SessionNotFoundError("Session not found")

        try:
            data = json.loads(payload)
        except json.JSONDecodeError as exc:
            raise SessionStoreError("Failed to decode session from Redis") from exc

        return _session_from_dict(data)

    def save_session(self, session: LessonSession) -> None:
        self._save_json(session)

    def delete_session(self, session_id: str) -> None:
        try:
            deleted = self._client.delete(self._session_key(session_id))
        except Exception as exc:
            raise SessionStoreError("Redis delete failed") from exc

        if deleted == 0:
            raise SessionNotFoundError("Session not found")

    @contextmanager
    def session_lock(self, session_id: str) -> Iterator[None]:
        try:
            lock = self._client.lock(
                self._lock_key(session_id),
                timeout=20,
                blocking_timeout=5,
            )
            acquired = lock.acquire(blocking=True)
        except Exception as exc:
            raise SessionStoreError("Redis lock acquisition failed") from exc

        if not acquired:
            raise SessionStoreError("Could not acquire session lock")

        try:
            yield
        finally:
            try:
                lock.release()
            except Exception:
                pass

    def is_healthy(self) -> bool:
        try:
            return bool(self._client.ping())
        except Exception as exc:
            raise SessionStoreError("Redis ping failed") from exc

    def _save_json(self, session: LessonSession) -> None:
        payload = json.dumps(_session_to_dict(session))
        key = self._session_key(session.session_id)

        try:
            if self._session_ttl_seconds:
                self._client.set(name=key, value=payload, ex=self._session_ttl_seconds)
                return

            self._client.set(name=key, value=payload)
        except Exception as exc:
            raise SessionStoreError("Redis write failed") from exc

    def _session_key(self, session_id: str) -> str:
        return f"{self._key_prefix}:{session_id}"

    def _lock_key(self, session_id: str) -> str:
        return f"{self._session_key(session_id)}:lock"


def _session_to_dict(session: LessonSession) -> dict[str, object]:
    payload = asdict(session)
    payload["stage"] = session.stage.value
    return payload


def _session_from_dict(data: dict[str, object]) -> LessonSession:
    try:
        stage = LessonStage(str(data["stage"]))
        words = [str(word) for word in data["words"]]
    except (KeyError, ValueError, TypeError) as exc:
        raise SessionStoreError("Redis session payload has invalid shape") from exc

    metadata_raw = data.get("metadata", {})
    metadata = {
        str(k): str(v)
        for k, v in (metadata_raw.items() if isinstance(metadata_raw, dict) else [])
    }

    return LessonSession(
        session_id=str(data["session_id"]),
        words=words,
        stage=stage,
        current_index=int(data.get("current_index", 0)),
        turns=int(data.get("turns", 0)),
        silence_streak=int(data.get("silence_streak", 0)),
        off_topic_streak=int(data.get("off_topic_streak", 0)),
        attempts_on_current=int(data.get("attempts_on_current", 0)),
        metadata=metadata,
    )
