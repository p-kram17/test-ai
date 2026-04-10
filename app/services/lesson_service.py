from __future__ import annotations

import re
from uuid import uuid4

from app.core.errors import InvalidLessonWordsError
from app.core.flow import LessonFlowController, LessonSession, LessonStage, TurnDirective
from app.schemas.lesson import SessionStateResponse, TurnResponse
from app.services.llm import LLMClient, LLMError
from app.services.session_store import InMemorySessionStore, SessionStore
from app.utils.prompts import build_fallback_response, build_system_prompt, build_user_prompt


class LessonService:
    def __init__(
        self,
        llm_client: LLMClient,
        default_words: list[str],
        min_lesson_words: int,
        max_lesson_words: int,
        max_assistant_chars: int,
        session_store: SessionStore | None = None,
    ) -> None:
        if min_lesson_words < 1:
            raise InvalidLessonWordsError("Minimum lesson words must be at least 1")
        if max_lesson_words < min_lesson_words:
            raise InvalidLessonWordsError("Maximum lesson words must be >= minimum")
        if max_assistant_chars < 1:
            raise InvalidLessonWordsError("Maximum assistant chars must be positive")

        self._llm_client = llm_client
        self._min_lesson_words = min_lesson_words
        self._max_lesson_words = max_lesson_words
        self._max_assistant_chars = max_assistant_chars
        self._flow = LessonFlowController()
        self._default_words = self._sanitize_words(default_words)
        self._session_store = session_store or InMemorySessionStore()

    def create_session(self, words: list[str] | None = None) -> TurnResponse:
        final_words = self._sanitize_words(words) if words is not None else list(self._default_words)
        session = LessonSession(session_id=str(uuid4()), words=final_words)
        self._session_store.create_session(session)
        with self._session_store.session_lock(session.session_id):
            directive = self._flow.start_lesson(session)
            self._session_store.save_session(session)

        assistant_text = self._render_assistant_text(session, directive)
        return self._to_response(session, assistant_text)

    def process_turn(self, session_id: str, child_text: str | None) -> TurnResponse:
        with self._session_store.session_lock(session_id):
            session = self._session_store.get_session(session_id)
            directive = self._flow.process_turn(session, child_text)
            self._session_store.save_session(session)

        assistant_text = self._render_assistant_text(session, directive)
        return self._to_response(session, assistant_text)

    def get_session(self, session_id: str) -> SessionStateResponse:
        with self._session_store.session_lock(session_id):
            session = self._session_store.get_session(session_id)
        return self._to_state_response(session)

    def delete_session(self, session_id: str) -> None:
        with self._session_store.session_lock(session_id):
            self._session_store.delete_session(session_id)

    def is_ready(self) -> bool:
        return self._session_store.is_healthy()

    def _render_assistant_text(self, session: LessonSession, directive: TurnDirective) -> str:
        system_prompt = build_system_prompt()
        user_prompt = build_user_prompt(session, directive)

        try:
            generated = self._llm_client.generate_reply(
                system_prompt=system_prompt,
                user_prompt=user_prompt,
            )
            return self._normalize_output(generated)
        except LLMError:
            return build_fallback_response(session, directive)

    @staticmethod
    def _to_response(session: LessonSession, assistant_text: str) -> TurnResponse:
        return TurnResponse(
            session_id=session.session_id,
            stage=session.stage,
            words=session.words,
            current_word=session.current_word,
            practiced_words=session.practiced_words,
            turns=session.turns,
            assistant_text=assistant_text,
            completed=session.stage == LessonStage.COMPLETED,
        )

    @staticmethod
    def _to_state_response(session: LessonSession) -> SessionStateResponse:
        return SessionStateResponse(
            session_id=session.session_id,
            stage=session.stage,
            words=session.words,
            current_word=session.current_word,
            practiced_words=session.practiced_words,
            turns=session.turns,
            completed=session.stage == LessonStage.COMPLETED,
        )

    def _normalize_output(self, text: str) -> str:
        normalized = " ".join(text.strip().split())
        return normalized[:self._max_assistant_chars] if len(normalized) > self._max_assistant_chars else normalized

    def _sanitize_words(self, words: list[str] | None) -> list[str]:
        if words is None:
            raise InvalidLessonWordsError("Words list cannot be null")

        cleaned: list[str] = []
        for raw_word in words:
            word = re.sub(r"[^a-zA-Z]", "", raw_word.strip().lower())
            if word:
                cleaned.append(word)

        unique_words = list(dict.fromkeys(cleaned))
        if not (self._min_lesson_words <= len(unique_words) <= self._max_lesson_words):
            raise InvalidLessonWordsError(
                f"Provide from {self._min_lesson_words} to {self._max_lesson_words} unique words"
            )

        return unique_words
