import asyncio
import os

import httpx
from fastapi import FastAPI

from app.core.config import get_settings
from app.main import create_app


API_PREFIX = "/api/v1"


def _build_test_app() -> FastAPI:
    os.environ["SESSION_STORE_BACKEND"] = "memory"
    os.environ["DEFAULT_WORDS"] = "cat,dog,bird"
    os.environ["MIN_LESSON_WORDS"] = "3"
    os.environ["MAX_LESSON_WORDS"] = "5"
    os.environ["MAX_ASSISTANT_CHARS"] = "220"
    get_settings.cache_clear()
    return create_app()


async def _request(
    app: FastAPI,
    method: str,
    path: str,
    json: dict | None = None,
    headers: dict[str, str] | None = None,
) -> httpx.Response:
    transport = httpx.ASGITransport(app=app)

    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        return await client.request(method, path, json=json, headers=headers)


def test_healthcheck() -> None:
    app = _build_test_app()
    response = asyncio.run(_request(app, "GET", f"{API_PREFIX}/health"))

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_readiness() -> None:
    app = _build_test_app()
    response = asyncio.run(_request(app, "GET", f"{API_PREFIX}/ready"))

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "session_store": "ok"}


def test_session_lifecycle_via_api() -> None:
    app = _build_test_app()

    start = asyncio.run(
        _request(app, "POST", f"{API_PREFIX}/sessions", json={"words": ["cat", "dog", "bird"]})
    )
    assert start.status_code == 201

    payload = start.json()
    session_id = payload["session_id"]
    assert payload["current_word"] == "cat"
    assert payload["stage"] == "practice"
    assert payload["completed"] is False

    session_state = asyncio.run(_request(app, "GET", f"{API_PREFIX}/sessions/{session_id}"))
    assert session_state.status_code == 200
    assert session_state.json()["session_id"] == session_id

    turn_1 = asyncio.run(
        _request(app, "POST", f"{API_PREFIX}/sessions/{session_id}/turn", json={"child_text": "cat"})
    )
    assert turn_1.status_code == 200
    assert turn_1.json()["current_word"] == "dog"

    turn_2 = asyncio.run(
        _request(app, "POST", f"{API_PREFIX}/sessions/{session_id}/turn", json={"child_text": "dog"})
    )
    assert turn_2.status_code == 200
    assert turn_2.json()["current_word"] == "bird"

    done = asyncio.run(
        _request(app, "POST", f"{API_PREFIX}/sessions/{session_id}/turn", json={"child_text": "bird"})
    )
    assert done.status_code == 200
    assert done.json()["completed"] is True
    assert done.json()["current_word"] is None

    deleted = asyncio.run(_request(app, "DELETE", f"{API_PREFIX}/sessions/{session_id}"))
    assert deleted.status_code == 204

    missing_after_delete = asyncio.run(_request(app, "GET", f"{API_PREFIX}/sessions/{session_id}"))
    assert missing_after_delete.status_code == 404
    assert missing_after_delete.json()["code"] == "SESSION_NOT_FOUND"


def test_sessions_endpoint_returns_422_on_invalid_words() -> None:
    app = _build_test_app()
    response = asyncio.run(
        _request(app, "POST", f"{API_PREFIX}/sessions", json={"words": ["cat", "dog"]})
    )

    assert response.status_code == 422
    payload = response.json()
    assert payload["code"] == "INVALID_LESSON_WORDS"
    assert "3 to 5" in payload["message"]


def test_turn_endpoint_returns_404_for_missing_session() -> None:
    app = _build_test_app()
    response = asyncio.run(
        _request(app, "POST", f"{API_PREFIX}/sessions/missing-id/turn", json={"child_text": "cat"})
    )

    assert response.status_code == 404
    payload = response.json()
    assert payload["code"] == "SESSION_NOT_FOUND"
    assert payload["message"] == "Session not found"


def test_request_id_header_passthrough() -> None:
    app = _build_test_app()
    response = asyncio.run(
        _request(
            app,
            "GET",
            f"{API_PREFIX}/health",
            headers={"X-Request-ID": "req-123"},
        )
    )

    assert response.status_code == 200
    assert response.headers["X-Request-ID"] == "req-123"
