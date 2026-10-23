"""
Document — the user-editable layer derived from a Transcript.
"""

import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, Text, func
from sqlalchemy.dialects.mysql import LONGTEXT
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.types import UUIDBinary


class Document(Base):
    __tablename__ = "documents"

    id: Mapped[uuid.UUID] = mapped_column(
        UUIDBinary, primary_key=True, default=uuid.uuid4
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUIDBinary,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    transcript_id: Mapped[uuid.UUID] = mapped_column(
        UUIDBinary,
        ForeignKey("transcripts.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
        index=True,
    )

    title: Mapped[str] = mapped_column(String(255), nullable=False)

    # Tiptap / ProseMirror JSON; large enough for long transcripts.
    content_json: Mapped[str] = mapped_column(
        Text().with_variant(LONGTEXT, "mysql"), nullable=False
    )
    # Denormalized plain text for search/export.
    content_text: Mapped[str] = mapped_column(
        Text().with_variant(LONGTEXT, "mysql"), nullable=False
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.current_timestamp()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        server_default=func.current_timestamp(),
        onupdate=func.current_timestamp(),
    )

    def __repr__(self) -> str:
        return f"<Document id={self.id} title={self.title!r}>"