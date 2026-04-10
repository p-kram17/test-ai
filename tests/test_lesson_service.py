import pytest

from app.core.errors import InvalidLessonWordsError, SessionNotFoundError
from app.services.lesson_service import LessonService
from app.services.llm import NoopLLMClient


def build_service() -> LessonService:
    return LessonService(
        llm_client=NoopLLMClient(),
        default_words=["cat", "dog", "bird"],
        min_lesson_words=3,
        max_lesson_words=5,
        max_assistant_chars=220,
    )


def test_happy_path_finishes_lesson() -> None:
    service = build_service()

    start = service.create_session()
    assert start.stage == "practice"
    assert start.current_word == "cat"
    assert not start.completed

    step_1 = service.process_turn(start.session_id, "cat")
    assert step_1.current_word == "dog"
    assert step_1.practiced_words == ["cat"]
    assert not step_1.completed

    step_2 = service.process_turn(start.session_id, "I see dog")
    assert step_2.current_word == "bird"
    assert step_2.practiced_words == ["cat", "dog"]
    assert not step_2.completed

    step_3 = service.process_turn(start.session_id, "bird")
    assert step_3.current_word is None
    assert step_3.practiced_words == ["cat", "dog", "bird"]
    assert step_3.completed
    assert "bye" in step_3.assistant_text.lower()


def test_silence_off_topic_and_partial_flow() -> None:
    service = build_service()

    start = service.create_session(["cat", "dog", "bird"])

    silent = service.process_turn(start.session_id, "")
    assert silent.current_word == "cat"
    assert not silent.completed
    assert "try" in silent.assistant_text.lower()

    off_topic = service.process_turn(start.session_id, "I like pizza")
    assert off_topic.current_word == "cat"
    assert not off_topic.completed
    assert "cat" in off_topic.assistant_text.lower()

    partial = service.process_turn(start.session_id, "cot")
    assert partial.current_word == "cat"
    assert not partial.completed
    assert "word is cat" in partial.assistant_text.lower()


def test_rejects_invalid_word_set() -> None:
    service = build_service()

    with pytest.raises(InvalidLessonWordsError):
        service.create_session(["cat", "dog"])


def test_raises_when_session_not_found() -> None:
    service = build_service()

    with pytest.raises(SessionNotFoundError):
        service.process_turn("missing-session", "cat")


def test_completed_session_returns_completed_on_next_turn() -> None:
    service = build_service()
    start = service.create_session(["cat", "dog", "bird"])

    service.process_turn(start.session_id, "cat")
    service.process_turn(start.session_id, "dog")
    done = service.process_turn(start.session_id, "bird")

    after_done = service.process_turn(start.session_id, "anything")
    assert done.completed
    assert after_done.completed
    assert after_done.turns == done.turns
    assert after_done.current_word is None


def test_get_and_delete_session() -> None:
    service = build_service()
    created = service.create_session(["cat", "dog", "bird"])

    state = service.get_session(created.session_id)
    assert state.session_id == created.session_id
    assert state.current_word == "cat"

    service.delete_session(created.session_id)

    with pytest.raises(SessionNotFoundError):
        service.get_session(created.session_id)
