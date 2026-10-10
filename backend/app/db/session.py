"""
Database engine and session factory.

The engine is created lazily and shared process-wide. Sessions are
created per-request via the `get_db` dependency.

Note: `pool_pre_ping=True` reconnects transparently when MySQL drops
an idle connection. Without it, the first request after a long idle
period fails with "MySQL server has gone away".
"""

from collections.abc import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings

_settings = get_settings()

engine = create_engine(
    _settings.database_url,
    pool_pre_ping=True,
    pool_recycle=3600,
    echo=False,
)

SessionLocal = sessionmaker(
    bind=engine,
    autoflush=False,
    autocommit=False,
    expire_on_commit=False,
)


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency that yields a database session.

    The session is closed at the end of the request, whether the
    handler succeeded or raised.
    """
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()