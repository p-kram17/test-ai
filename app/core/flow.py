from __future__ import annotations

import re
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from enum import Enum

PARTIAL_MATCH_THRESHOLD = 0.65


class LessonStage(str, Enum):
    GREETING = "greeting"
    PRACTICE = "practice"
    GOODBYE = "goodbye"
    COMPLETED = "completed"


class TurnOutcome(str, Enum):
    GREETING = "greeting"
    CORRECT = "correct"
    PARTIAL = "partial"
    SILENCE = "silence"
    OFF_TOPIC = "off_topic"
    GOODBYE = "goodbye"
    COMPLETED = "completed"


class InputEvaluation(str, Enum):
    CORRECT = "correct"
    PARTIAL = "partial"
    SILENCE = "silence"
    OFF_TOPIC = "off_topic"


@dataclass
class LessonSession:
    session_id: str
    words: list[str]
    stage: LessonStage = LessonStage.GREETING
    current_index: int = 0
    turns: int = 0
    silence_streak: int = 0
    off_topic_streak: int = 0
    attempts_on_current: int = 0
    metadata: dict[str, str] = field(default_factory=dict)

    @property
    def current_word(self) -> str | None:
        if self.current_index >= len(self.words):
            return None
        return self.words[self.current_index]

    @property
    def practiced_words(self) -> list[str]:
        return self.words[: self.current_index]


@dataclass
class TurnDirective:
    outcome: TurnOutcome
    expected_word: str | None
    next_word: str | None
    child_text: str
    silence_streak: int
    off_topic_streak: int
    attempts_on_current: int


def _tokenize(text: str) -> list[str]:
    return re.findall(r"[a-zA-Z']+", text.lower())


def evaluate_child_input(
    text: str, expected_word: str, lesson_words: list[str]
) -> InputEvaluation:
    tokens = _tokenize(text)
    if not tokens:
        return InputEvaluation.SILENCE

    if expected_word in tokens:
        return InputEvaluation.CORRECT

    if any(
        SequenceMatcher(None, token, expected_word).ratio() >= PARTIAL_MATCH_THRESHOLD
        for token in tokens
    ):
        return InputEvaluation.PARTIAL

    if any(word in tokens for word in lesson_words):
        return InputEvaluation.PARTIAL

    return InputEvaluation.OFF_TOPIC


class LessonFlowController:
    """State machine for Charlie lesson progression."""

    def start_lesson(self, session: LessonSession) -> TurnDirective:
        session.stage = LessonStage.PRACTICE
        return self._directive(
            session=session,
            outcome=TurnOutcome.GREETING,
            child_text="",
            expected_word=session.current_word,
            next_word=session.current_word,
            silence_streak=0,
            off_topic_streak=0,
            attempts_on_current=0,
        )

    def process_turn(
        self, session: LessonSession, child_text: str | None
    ) -> TurnDirective:
        text = (child_text or "").strip()

        if session.stage != LessonStage.PRACTICE or not session.current_word:
            session.stage = LessonStage.COMPLETED
            return self._directive(
                session=session,
                outcome=TurnOutcome.COMPLETED,
                child_text=text,
                expected_word=None,
                next_word=None,
            )

        session.turns += 1
        expected_word = session.current_word
        evaluation = evaluate_child_input(text, expected_word, session.words)

        if evaluation == InputEvaluation.SILENCE:
            session.silence_streak += 1
            session.attempts_on_current += 1
            return self._directive(
                session=session,
                outcome=TurnOutcome.SILENCE,
                child_text=text,
                expected_word=expected_word,
                next_word=expected_word,
            )

        if evaluation == InputEvaluation.OFF_TOPIC:
            session.off_topic_streak += 1
            session.silence_streak = 0
            session.attempts_on_current += 1
            return self._directive(
                session=session,
                outcome=TurnOutcome.OFF_TOPIC,
                child_text=text,
                expected_word=expected_word,
                next_word=expected_word,
            )

        if evaluation == InputEvaluation.PARTIAL:
            session.silence_streak = 0
            session.off_topic_streak = 0
            session.attempts_on_current += 1
            return self._directive(
                session=session,
                outcome=TurnOutcome.PARTIAL,
                child_text=text,
                expected_word=expected_word,
                next_word=expected_word,
            )

        session.silence_streak = 0
        session.off_topic_streak = 0
        session.attempts_on_current = 0
        session.current_index += 1

        if session.current_index >= len(session.words):
            session.stage = LessonStage.COMPLETED
            return self._directive(
                session=session,
                outcome=TurnOutcome.GOODBYE,
                child_text=text,
                expected_word=expected_word,
                next_word=None,
                silence_streak=0,
                off_topic_streak=0,
                attempts_on_current=0,
            )

        return self._directive(
            session=session,
            outcome=TurnOutcome.CORRECT,
            child_text=text,
            expected_word=expected_word,
            next_word=session.current_word,
            silence_streak=0,
            off_topic_streak=0,
            attempts_on_current=0,
        )

    @staticmethod
    def _directive(
        *,
        session: LessonSession,
        outcome: TurnOutcome,
        child_text: str,
        expected_word: str | None,
        next_word: str | None,
        silence_streak: int | None = None,
        off_topic_streak: int | None = None,
        attempts_on_current: int | None = None,
    ) -> TurnDirective:
        return TurnDirective(
            outcome=outcome,
            expected_word=expected_word,
            next_word=next_word,
            child_text=child_text,
            silence_streak=(
                session.silence_streak if silence_streak is None else silence_streak
            ),
            off_topic_streak=(
                session.off_topic_streak
                if off_topic_streak is None
                else off_topic_streak
            ),
            attempts_on_current=(
                session.attempts_on_current
                if attempts_on_current is None
                else attempts_on_current
            ),
        )
