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


class TranscriptionJobDetail(TranscriptionJobResponse):
    """Extended view with transcript summary (for /jobs/{id} in 4F)."""

    has_transcript: bool = False
    segment_count: int = 0