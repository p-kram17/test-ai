from __future__ import annotations

from fastapi import APIRouter, Response, status

from app.core.errors import SessionStoreError
from app.schemas.common import HealthResponse, ReadinessResponse
from app.schemas.lesson import CreateSessionRequest, SessionStateResponse, TurnRequest, TurnResponse
from app.services.lesson_service import LessonService


def build_router(service: LessonService) -> APIRouter:
    router = APIRouter(prefix="/api/v1", tags=["v1"])

    @router.get("/health", response_model=HealthResponse)
    def health() -> HealthResponse:
        return HealthResponse(status="ok")

    @router.get("/live", response_model=HealthResponse)
    def liveness() -> HealthResponse:
        return HealthResponse(status="ok")

    @router.get("/ready", response_model=ReadinessResponse)
    def readiness() -> ReadinessResponse:
        ready = service.is_ready()
        if not ready:
            raise SessionStoreError("Session store is unavailable")
        return ReadinessResponse(status="ok", session_store="ok")

    @router.post("/sessions", response_model=TurnResponse, status_code=status.HTTP_201_CREATED)
    def create_session(payload: CreateSessionRequest) -> TurnResponse:
        return service.create_session(payload.words)

    @router.get("/sessions/{session_id}", response_model=SessionStateResponse)
    def get_session(session_id: str) -> SessionStateResponse:
        return service.get_session(session_id)

    @router.delete("/sessions/{session_id}", status_code=status.HTTP_204_NO_CONTENT)
    def delete_session(session_id: str) -> Response:
        service.delete_session(session_id)
        return Response(status_code=status.HTTP_204_NO_CONTENT)

    @router.post("/sessions/{session_id}/turn", response_model=TurnResponse)
    def turn(session_id: str, payload: TurnRequest) -> TurnResponse:
        return service.process_turn(session_id, payload.child_text)

    return router
