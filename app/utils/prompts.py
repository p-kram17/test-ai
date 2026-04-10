from __future__ import annotations

from collections.abc import Callable

from app.core.flow import LessonSession, TurnDirective, TurnOutcome

InstructionBuilder = Callable[[TurnDirective], str]


def build_system_prompt() -> str:
    return (
        "You are Charlie, a playful and kind 8-year-old fox from London. "
        "You help kids age 4-8 learn English words. "
        "Rules: Keep replies in English only, 1-2 short sentences, use simple A1 words, "
        "be warm and encouraging, never lecture, stay on lesson goal."
    )


def build_user_prompt(session: LessonSession, directive: TurnDirective) -> str:
    words = ", ".join(session.words)
    expected = directive.expected_word or ""
    child_text = directive.child_text or "(silence)"

    base_context = (
        f"Lesson words: {words}\n"
        f"Current expected word: {expected or 'none'}\n"
        f"Child said: {child_text}\n"
        f"Turn outcome: {directive.outcome.value}\n"
        f"Silence streak: {directive.silence_streak}\n"
        f"Off-topic streak: {directive.off_topic_streak}\n"
    )

    instruction = _instruction_for_outcome(directive)
    return f"{base_context}\nInstruction: {instruction}"


def build_fallback_response(_session: LessonSession, directive: TurnDirective) -> str:
    builder = _FALLBACK_BUILDERS.get(directive.outcome, _fallback_completed)
    return builder(directive)


def _instruction_for_outcome(directive: TurnDirective) -> str:
    builder = _INSTRUCTION_BUILDERS.get(directive.outcome, _instruction_completed)
    return builder(directive)


def _instruction_greeting(directive: TurnDirective) -> str:
    return f"Greet the child and start the game. Ask the child to say '{directive.next_word}'."


def _instruction_correct(directive: TurnDirective) -> str:
    return f"Praise the child. Ask to say the next word '{directive.next_word}'."


def _instruction_partial(directive: TurnDirective) -> str:
    return (
        f"Child was close. Say the correct word '{directive.expected_word}' clearly and ask to repeat it."
    )


def _instruction_silence(directive: TurnDirective) -> str:
    instruction = (
        f"Child was silent. Encourage gently and ask to try '{directive.expected_word}' again."
    )
    if directive.silence_streak >= 2 and directive.expected_word:
        instruction += f" Add a tiny hint: it starts with '{directive.expected_word[0]}'."
    return instruction


def _instruction_off_topic(directive: TurnDirective) -> str:
    return (
        f"Child went off-topic. Be kind, redirect to lesson, and ask for '{directive.expected_word}'."
    )


def _instruction_goodbye(_directive: TurnDirective) -> str:
    return "Celebrate finishing the lesson and say a short friendly goodbye."


def _instruction_completed(_directive: TurnDirective) -> str:
    return "The lesson is complete. Say a brief friendly closing line."


def _fallback_greeting(directive: TurnDirective) -> str:
    return f"Hi! I am Charlie. Let's play words. Say {directive.next_word}."


def _fallback_correct(directive: TurnDirective) -> str:
    return f"Great job! Now say {directive.next_word}."


def _fallback_partial(directive: TurnDirective) -> str:
    return f"Nice try! The word is {directive.expected_word}. Can you say {directive.expected_word}?"


def _fallback_silence(directive: TurnDirective) -> str:
    if directive.silence_streak >= 2 and directive.expected_word:
        return f"You can do it! Try {directive.expected_word}. It starts with {directive.expected_word[0]}."
    return f"That is okay. Try saying {directive.expected_word}."


def _fallback_off_topic(directive: TurnDirective) -> str:
    return f"Good thought! Now let's go back. Please say {directive.expected_word}."


def _fallback_goodbye(_directive: TurnDirective) -> str:
    return "Awesome work today! Bye-bye, little star."


def _fallback_completed(_directive: TurnDirective) -> str:
    return "Great lesson today. See you soon!"


_INSTRUCTION_BUILDERS: dict[TurnOutcome, InstructionBuilder] = {
    TurnOutcome.GREETING: _instruction_greeting,
    TurnOutcome.CORRECT: _instruction_correct,
    TurnOutcome.PARTIAL: _instruction_partial,
    TurnOutcome.SILENCE: _instruction_silence,
    TurnOutcome.OFF_TOPIC: _instruction_off_topic,
    TurnOutcome.GOODBYE: _instruction_goodbye,
}

_FALLBACK_BUILDERS: dict[TurnOutcome, InstructionBuilder] = {
    TurnOutcome.GREETING: _fallback_greeting,
    TurnOutcome.CORRECT: _fallback_correct,
    TurnOutcome.PARTIAL: _fallback_partial,
    TurnOutcome.SILENCE: _fallback_silence,
    TurnOutcome.OFF_TOPIC: _fallback_off_topic,
    TurnOutcome.GOODBYE: _fallback_goodbye,
}
