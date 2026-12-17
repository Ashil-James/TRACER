from __future__ import annotations

from datetime import datetime, timezone
from fastapi import APIRouter, HTTPException, Request, status

from app.database.connection import check_database_health
from app.schemas.camera import HealthResponse

router = APIRouter(tags=["System"])


@router.get("/health", response_model=HealthResponse)
def health_check(request: Request) -> HealthResponse:
    try:
        db_ok = check_database_health()
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Database connection failed: {exc}",
        ) from exc

    if not db_ok:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database health check returned unexpected result.",
        )

    worker = getattr(request.app.state, "video_worker", None)
    worker_running = bool(worker and worker.is_running)

    return HealthResponse(
        status="ok",
        database="connected",
        worker_running=worker_running,
        timestamp=datetime.now(timezone.utc),
    )
