from __future__ import annotations

from pydantic import BaseModel, Field

from app.core.flow import LessonStage


class CreateSessionRequest(BaseModel):
    words: list[str] | None = Field(
        default=None,
        description="Custom lesson words (3 to 5 words).",
    )


class TurnRequest(BaseModel):
    child_text: str | None = Field(default="", description="What child said")


class SessionStateResponse(BaseModel):
    session_id: str
    stage: LessonStage
    words: list[str]
    current_word: str | None
    practiced_words: list[str]
    turns: int
    completed: bool


class TurnResponse(SessionStateResponse):
    assistant_text: str
