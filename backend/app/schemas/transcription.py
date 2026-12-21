"""Transcription-related Pydantic schemas."""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict

from app.models.transcription_job import JobStatus, SourceType


class TranscriptionJobResponse(BaseModel):
    """Summary of a transcription job. Returned by upload + polling."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    status: JobStatus
    source_type: SourceType
    original_filename: str
    duration_seconds: float | None
    language: str | None
    error_message: str | None
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    document_id: uuid.UUID | None = None
    document_title: str | None = None  


class TranscriptionJobDetail(TranscriptionJobResponse):
    """Extended view with transcript summary (for /jobs/{id} in 4F)."""

    has_transcript: bool = False
    segment_count: int = 0
class TranscriptSegmentPublic(BaseModel):
    """One segment as exposed to the client."""

    model_config = ConfigDict(from_attributes=True)

    segment_index: int
    start_ms: int
    end_ms: int
    text: str
    speaker_label: str | None
    confidence: float | None


class TranscriptResponse(BaseModel):
    """Transcript + segments for a completed job."""

    transcript_id: uuid.UUID
    job_id: uuid.UUID
    language: str
    full_text: str
    segments: list[TranscriptSegmentPublic]