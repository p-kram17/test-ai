from __future__ import annotations

import json
import logging
import time
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.api.routes import build_router
from app.core.config import Settings, get_settings
from app.core.errors import InvalidLessonWordsError, SessionNotFoundError, SessionStoreError
from app.schemas.common import ErrorResponse
from app.services.lesson_service import LessonService
from app.services.llm import GroqLLMClient, LLMClient, LLMError, NoopLLMClient
from app.services.session_store import InMemorySessionStore, RedisSessionStore, SessionStore

logger = logging.getLogger("charlie.api")


def _build_llm_client(settings: Settings) -> LLMClient:
    if not settings.groq_api_key:
        return NoopLLMClient()

    try:
        return GroqLLMClient(api_key=settings.groq_api_key, model=settings.groq_model)
    except LLMError:
        return NoopLLMClient()


def _build_session_store(settings: Settings) -> SessionStore:
    if settings.session_store_backend == "redis":
        return RedisSessionStore(
            redis_url=settings.redis_url,
            key_prefix=settings.redis_key_prefix,
            session_ttl_seconds=settings.session_ttl_seconds,
        )
    return InMemorySessionStore()


def _request_id(request: Request) -> str:
    return getattr(request.state, "request_id", "unknown")


def _error_response(
    request: Request,
    *,
    status_code: int,
    code: str,
    message: str,
    details: dict | None = None,
) -> JSONResponse:
    payload = ErrorResponse(
        code=code,
        message=message,
        details=details,
        request_id=_request_id(request),
    )
    return JSONResponse(status_code=status_code, content=payload.dict())


def create_app() -> FastAPI:
    settings = get_settings()
    llm_client = _build_llm_client(settings)
    session_store = _build_session_store(settings)
    service = LessonService(
        llm_client=llm_client,
        default_words=settings.default_words,
        min_lesson_words=settings.min_lesson_words,
        max_lesson_words=settings.max_lesson_words,
        max_assistant_chars=settings.max_assistant_chars,
        session_store=session_store,
    )

    app = FastAPI(title="Charlie AI Lesson Core", version="0.3.0")

    @app.middleware("http")
    async def request_context_middleware(request: Request, call_next):
        request_id = request.headers.get("X-Request-ID") or str(uuid4())
        request.state.request_id = request_id
        started = time.perf_counter()

        try:
            response = await call_next(request)
        except Exception:
            duration_ms = int((time.perf_counter() - started) * 1000)
            logger.exception(
                json.dumps(
                    {
                        "request_id": request_id,
                        "method": request.method,
                        "path": request.url.path,
                        "status_code": 500,
                        "duration_ms": duration_ms,
                    }
                )
            )
            raise

        response.headers["X-Request-ID"] = request_id

        duration_ms = int((time.perf_counter() - started) * 1000)
        logger.info(
            json.dumps(
                {
                    "request_id": request_id,
                    "method": request.method,
                    "path": request.url.path,
                    "status_code": response.status_code,
                    "duration_ms": duration_ms,
                }
            )
        )
        return response

    @app.exception_handler(InvalidLessonWordsError)
    async def invalid_words_handler(request: Request, exc: InvalidLessonWordsError):
        return _error_response(
            request,
            status_code=422,
            code="INVALID_LESSON_WORDS",
            message=str(exc),
        )

    @app.exception_handler(SessionNotFoundError)
    async def session_not_found_handler(request: Request, _exc: SessionNotFoundError):
        return _error_response(
            request,
            status_code=404,
            code="SESSION_NOT_FOUND",
            message="Session not found",
        )

    @app.exception_handler(SessionStoreError)
    async def session_store_handler(request: Request, exc: SessionStoreError):
        return _error_response(
            request,
            status_code=503,
            code="SESSION_STORE_UNAVAILABLE",
            message=str(exc),
        )

    @app.exception_handler(RequestValidationError)
    async def validation_handler(request: Request, exc: RequestValidationError):
        return _error_response(
            request,
            status_code=422,
            code="VALIDATION_ERROR",
            message="Request validation failed",
            details={"errors": exc.errors()},
        )

    @app.exception_handler(HTTPException)
    async def http_exception_handler(request: Request, exc: HTTPException):
        detail_message = exc.detail if isinstance(exc.detail, str) else "HTTP error"
        details = exc.detail if isinstance(exc.detail, dict) else None
        return _error_response(
            request,
            status_code=exc.status_code,
            code=f"HTTP_{exc.status_code}",
            message=detail_message,
            details=details,
        )

    @app.exception_handler(Exception)
    async def unhandled_handler(request: Request, _exc: Exception):
        return _error_response(
            request,
            status_code=500,
            code="INTERNAL_ERROR",
            message="Internal server error",
        )

    app.include_router(build_router(service))
    return app


app = create_app()
