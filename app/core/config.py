import os
from pathlib import Path
from functools import lru_cache
from dataclasses import dataclass


ENV_FILE = Path(".env")


def _load_env_file() -> dict[str, str]:
    if not ENV_FILE.exists():
        return {}

    result: dict[str, str] = {}

    for raw_line in ENV_FILE.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()

        if not line or line.startswith("#") or "=" not in line:
            continue

        key, value = line.split("=", 1)
        result[key.strip()] = value.strip().strip('"').strip("'")

    return result


@dataclass(frozen=True)
class Settings:
    groq_api_key: str | None
    groq_model: str
    default_words_raw: str
    min_lesson_words: int
    max_lesson_words: int
    max_assistant_chars: int
    session_store_backend: str
    redis_url: str
    redis_key_prefix: str
    session_ttl_seconds: int

    @property
    def default_words(self) -> list[str]:
        words = [
            word.strip().lower()
            for word in self.default_words_raw.split(",")
            if word.strip()
        ]
        return words or ["cat", "dog", "bird"]


@lru_cache
def get_settings() -> Settings:
    from_file = _load_env_file()

    groq_api_key = os.getenv("GROQ_API_KEY", from_file.get("GROQ_API_KEY"))
    groq_model = os.getenv(
        "GROQ_MODEL", from_file.get("GROQ_MODEL", "llama-3.1-8b-instant")
    )
    default_words_raw = os.getenv(
        "DEFAULT_WORDS", from_file.get("DEFAULT_WORDS", "cat,dog,bird")
    )
    min_lesson_words = _parse_int(
        name="MIN_LESSON_WORDS",
        value=os.getenv("MIN_LESSON_WORDS", from_file.get("MIN_LESSON_WORDS")),
        default=3,
    )
    max_lesson_words = _parse_int(
        name="MAX_LESSON_WORDS",
        value=os.getenv("MAX_LESSON_WORDS", from_file.get("MAX_LESSON_WORDS")),
        default=5,
    )
    max_assistant_chars = _parse_int(
        name="MAX_ASSISTANT_CHARS",
        value=os.getenv("MAX_ASSISTANT_CHARS", from_file.get("MAX_ASSISTANT_CHARS")),
        default=220,
    )
    session_store_backend = os.getenv(
        "SESSION_STORE_BACKEND",
        from_file.get("SESSION_STORE_BACKEND", "memory"),
    ).strip().lower()
    redis_url = os.getenv("REDIS_URL", from_file.get("REDIS_URL", "redis://redis:6379/0"))
    redis_key_prefix = os.getenv(
        "REDIS_SESSION_KEY_PREFIX",
        from_file.get("REDIS_SESSION_KEY_PREFIX", "charlie:lesson:session"),
    )
    session_ttl_seconds = _parse_int(
        name="SESSION_TTL_SECONDS",
        value=os.getenv("SESSION_TTL_SECONDS", from_file.get("SESSION_TTL_SECONDS")),
        default=86400,
    )

    if min_lesson_words < 1:
        raise ValueError("MIN_LESSON_WORDS must be at least 1")
    if max_lesson_words < min_lesson_words:
        raise ValueError("MAX_LESSON_WORDS must be greater than or equal to MIN_LESSON_WORDS")
    if max_assistant_chars < 1:
        raise ValueError("MAX_ASSISTANT_CHARS must be positive")
    if session_store_backend not in {"memory", "redis"}:
        raise ValueError("SESSION_STORE_BACKEND must be either 'memory' or 'redis'")
    if session_ttl_seconds < 1:
        raise ValueError("SESSION_TTL_SECONDS must be positive")

    return Settings(
        groq_api_key=groq_api_key,
        groq_model=groq_model,
        default_words_raw=default_words_raw,
        min_lesson_words=min_lesson_words,
        max_lesson_words=max_lesson_words,
        max_assistant_chars=max_assistant_chars,
        session_store_backend=session_store_backend,
        redis_url=redis_url,
        redis_key_prefix=redis_key_prefix,
        session_ttl_seconds=session_ttl_seconds,
    )


def _parse_int(name: str, value: str | None, default: int) -> int:
    if value is None:
        return default

    try:
        return int(value)
    except ValueError as exc:
        raise ValueError(f"{name} must be an integer") from exc
