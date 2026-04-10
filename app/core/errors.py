class LessonServiceError(Exception):
    """Base error for lesson service domain."""


class SessionNotFoundError(LessonServiceError):
    """Raised when a session id does not exist."""


class InvalidLessonWordsError(LessonServiceError):
    """Raised when provided lesson words are invalid."""


class SessionStoreError(LessonServiceError):
    """Raised when session store operation fails."""
