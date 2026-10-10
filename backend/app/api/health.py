"""
Health check endpoint.

Used by:
- Docker Compose `healthcheck` directives
- Developers to confirm the backend is running
- The frontend (Phase 2C) to verify end-to-end connectivity

Reports two things independently:
- Service status: always "ok" if the process is alive.
- Database status: "ok" if `SELECT 1` succeeds, else "unavailable".

The endpoint never returns 500. A database outage should be visible
in the response body, not via HTTP error codes, so the app stays
responsive and the failure is diagnosable.
"""

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.session import get_db

router = APIRouter()


@router.get("/health")
def health(db: Session = Depends(get_db)) -> dict[str, str]:
    """Return service and database status.

    This handler is deliberately *synchronous*. SQLAlchemy's default
    driver (PyMySQL) is blocking. Making the route `async def` would
    run the blocking DB call on the event loop and stall other
    requests. FastAPI runs sync handlers in a threadpool, which is
    the correct choice here.
    """
    settings = get_settings()

    db_status = "unavailable"
    try:
        db.execute(text("SELECT 1"))
        db_status = "ok"
    except SQLAlchemyError:
        db_status = "unavailable"

    return {
        "status": "ok",
        "database": db_status,
        "app": settings.app_name,
        "env": settings.app_env,
    }