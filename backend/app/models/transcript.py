"""
Transcript — the recognized text for one completed transcription job.

Kept as a separate entity from the job for two reasons:
  - A failed job has no transcript.
  - The transcript is user-editable; the job is immutable bookkeeping.
"""

import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.db.types import UUIDBinary


class Transcript(Base):
    __tablename__ = "transcripts"

    id: Mapped[uuid.UUID] = mapped_column(
        UUIDBinary, primary_key=True, default=uuid.uuid4
    )

    job_id: Mapped[uuid.UUID] = mapped_column(
        UUIDBinary,
        ForeignKey("transcription_jobs.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
        index=True,
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUIDBinary,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    language: Mapped[str] = mapped_column(String(10), nullable=False)

    full_text: Mapped[str] = mapped_column(Text, nullable=False)

    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.current_timestamp()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        server_default=func.current_timestamp(),
        onupdate=func.current_timestamp(),
    )

    job: Mapped["TranscriptionJob"] = relationship(  # noqa: F821
        back_populates="transcript"
    )

    segments: Mapped[list["TranscriptSegment"]] = relationship(  # noqa: F821
        back_populates="transcript",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="TranscriptSegment.segment_index",
    )

    def __repr__(self) -> str:
        return f"<Transcript id={self.id} job_id={self.job_id} lang={self.language}>"