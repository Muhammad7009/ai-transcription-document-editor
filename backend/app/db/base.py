"""
SQLAlchemy declarative base.

Every ORM model in the application inherits from `Base`. Alembic's
autogenerate uses `Base.metadata` to detect schema changes, so all
models must be importable from a module that Alembic loads.

No models exist yet. Phase 3 adds the first one.
"""

from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    """Base class for all ORM models."""