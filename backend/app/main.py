"""
FastAPI application entry point.

Run in development:
    uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
"""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import auth, health
from app.core.config import get_settings

settings = get_settings()

app = FastAPI(
    title="AI Transcription & Document Editor",
    version="0.1.0",
    description="Backend API for transcription, editing, and export.",
    debug=settings.app_debug,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health.router, tags=["health"])
app.include_router(auth.router)


@app.get("/", tags=["root"])
def root() -> dict[str, str]:
    """Root endpoint. Confirms the API is reachable."""
    return {
        "name": settings.app_name,
        "version": "0.1.0",
        "docs": "/docs",
        "health": "/health",
    }