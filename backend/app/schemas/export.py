"""Export-related Pydantic schemas."""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class ExportRequest(BaseModel):
    """Request body for POST /documents/{id}/export."""

    format: str = Field(
        min_length=1,
        max_length=10,
        description="Export format: txt (docx, pdf in 8B/8C)",
    )


class ExportedFileResponse(BaseModel):
    """Export metadata returned to the client."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    document_id: uuid.UUID
    format: str
    file_size_bytes: int
    original_title: str
    created_at: datetime
    download_url: str = ""