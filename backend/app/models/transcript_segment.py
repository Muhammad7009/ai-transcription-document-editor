"""
TranscriptSegment — one timestamped span of a transcript.

Segments are the unit of playback sync, editing, and (in Phase 6)
speaker attribution.
"""

import uuid

from sqlalchemy import (
    Boolean,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.db.types import UUIDBinary


class TranscriptSegment(Base):
    __tablename__ = "transcript_segments"

    __table_args__ = (
        UniqueConstraint(
            "transcript_id",
            "segment_index",
            name="uq_transcript_segments_transcript_index",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUIDBinary, primary_key=True, default=uuid.uuid4
    )

    transcript_id: Mapped[uuid.UUID] = mapped_column(
        UUIDBinary,
        ForeignKey("transcripts.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    segment_index: Mapped[int] = mapped_column(Integer, nullable=False)

    start_ms: Mapped[int] = mapped_column(Integer, nullable=False)
    end_ms: Mapped[int] = mapped_column(Integer, nullable=False)

    text: Mapped[str] = mapped_column(Text, nullable=False)

    speaker_label: Mapped[str | None] = mapped_column(
        String(50), nullable=True, default=None
    )

    confidence: Mapped[float | None] = mapped_column(
        Float, nullable=True, default=None
    )

    edited_by_user: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="0"
    )

    transcript: Mapped["Transcript"] = relationship(  # noqa: F821
        back_populates="segments"
    )

    def __repr__(self) -> str:
        return (
            f"<TranscriptSegment idx={self.segment_index} "
            f"[{self.start_ms}-{self.end_ms}ms]>"
        )