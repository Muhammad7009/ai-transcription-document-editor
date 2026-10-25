"""Document-related Pydantic schemas."""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict


class DocumentResponse(BaseModel):
    """A document as returned to the client."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    transcript_id: uuid.UUID
    title: str
    content_json: str  # raw Tiptap JSON string; frontend parses
    content_text: str
    created_at: datetime
    updated_at: datetime