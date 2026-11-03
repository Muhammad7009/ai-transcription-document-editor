"""
ExportedFile — metadata for a generated document export.

Files themselves live on disk under EXPORT_DIR/{user_id}/.
Only the path and metadata are stored here.
"""

import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.types import UUIDBinary


class ExportedFile(Base):
    __tablename__ = "exported_files"

    id: Mapped[uuid.UUID] = mapped_column(
        UUIDBinary, primary_key=True, default=uuid.uuid4
    )

    document_id: Mapped[uuid.UUID] = mapped_column(
        UUIDBinary,
        ForeignKey("documents.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUIDBinary,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    format: Mapped[str] = mapped_column(String(10), nullable=False)

    file_path: Mapped[str] = mapped_column(String(500), nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)

    original_title: Mapped[str] = mapped_column(String(255), nullable=False)

    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.current_timestamp()
    )

    def __repr__(self) -> str:
        return (
            f"<ExportedFile id={self.id} format={self.format} "
            f"doc={self.document_id}>"
        )