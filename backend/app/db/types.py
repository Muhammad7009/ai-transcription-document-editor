"""
Custom SQLAlchemy column types.

`UUIDBinary` stores UUIDs as BINARY(16) in MySQL — compact and
index-friendly — while exposing `uuid.UUID` objects to Python code.
"""

import uuid

from sqlalchemy import BINARY, TypeDecorator


class UUIDBinary(TypeDecorator):
    """Store UUIDs as BINARY(16). Expose as `uuid.UUID` in Python."""

    impl = BINARY(16)
    cache_ok = True

    def process_bind_param(self, value, dialect):  # noqa: ANN001
        if value is None:
            return None
        if isinstance(value, uuid.UUID):
            return value.bytes
        if isinstance(value, bytes) and len(value) == 16:
            return value
        raise TypeError(f"Cannot bind UUID from value: {value!r}")

    def process_result_value(self, value, dialect):  # noqa: ANN001
        if value is None:
            return None
        if isinstance(value, bytes):
            return uuid.UUID(bytes=value)
        raise TypeError(f"Cannot read UUID from value: {value!r}")