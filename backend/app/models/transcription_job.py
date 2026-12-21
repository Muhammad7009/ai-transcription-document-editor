"""
TranscriptionJob — one attempt to transcribe an audio file.

Lifecycle:
  queued -> transcribing -> completed
                        \\-> failed

A job owns at most one Transcript (enforced by a UNIQUE constraint on
transcripts.job_id). Failures have no transcript.
"""

import enum
import uuid
from datetime import datetime


from sqlalchemy import (
    DateTime,
    Enum,
    Float,
    ForeignKey,
    String,
    Text,
    func,
    select,
)
from sqlalchemy.orm import (
    Mapped,
    column_property,
    mapped_column,
    relationship,
)

from app.db.base import Base
from app.db.types import UUIDBinary
from app.models.document import Document
from app.models.transcript import Transcript


class JobStatus(str, enum.Enum):
    """Processing states for a transcription job."""

    QUEUED = "queued"
    TRANSCRIBING = "transcribing"
    COMPLETED = "completed"
    FAILED = "failed"


class SourceType(str, enum.Enum):
    """Where the audio came from."""

    UPLOAD = "upload"
    RECORDING = "recording"  # reserved for Phase 5


class TranscriptionJob(Base):
    __tablename__ = "transcription_jobs"

    id: Mapped[uuid.UUID] = mapped_column(
        UUIDBinary, primary_key=True, default=uuid.uuid4
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUIDBinary,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    status: Mapped[JobStatus] = mapped_column(
        Enum(
            JobStatus,
            name="job_status",
            values_callable=lambda x: [e.value for e in x],
        ),
        nullable=False,
        default=JobStatus.QUEUED,
        server_default=JobStatus.QUEUED.value,
        index=True,
    )

    source_type: Mapped[SourceType] = mapped_column(
        Enum(
            SourceType,
            name="source_type",
            values_callable=lambda x: [e.value for e in x],
        ),
        nullable=False,
        default=SourceType.UPLOAD,
        server_default=SourceType.UPLOAD.value,
    )

    audio_path: Mapped[str] = mapped_column(String(500), nullable=False)
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)

    duration_seconds: Mapped[float | None] = mapped_column(
        Float, nullable=True, default=None
    )

    language: Mapped[str | None] = mapped_column(
        String(10), nullable=True, default=None
    )

    error_message: Mapped[str | None] = mapped_column(
        Text, nullable=True, default=None
    )

    whisper_model: Mapped[str | None] = mapped_column(
        String(50), nullable=True, default=None
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.current_timestamp()
    )
    started_at: Mapped[datetime | None] = mapped_column(
        DateTime, nullable=True, default=None
    )
    finished_at: Mapped[datetime | None] = mapped_column(
        DateTime, nullable=True, default=None
    )
    document_id: Mapped[uuid.UUID | None] = column_property(
        select(Document.id)
        .join(Transcript, Transcript.id == Document.transcript_id)
        .where(Transcript.job_id == id)
        .limit(1)
        .scalar_subquery()
    )

    document_title: Mapped[str | None] = column_property(
        select(Document.title)
        .join(Transcript, Transcript.id == Document.transcript_id)
        .where(Transcript.job_id == id)
        .limit(1)
        .scalar_subquery()
    )

    transcript: Mapped["Transcript | None"] = relationship(  # noqa: F821
        back_populates="job",
        cascade="all, delete-orphan",
        passive_deletes=True,
        uselist=False,
    )

    def __repr__(self) -> str:
        return (
            f"<TranscriptionJob id={self.id} status={self.status.value} "
            f"user_id={self.user_id}>"
        )