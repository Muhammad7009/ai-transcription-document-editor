"""Document-related Pydantic schemas."""

import json
import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator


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


class DocumentUpdate(BaseModel):
    """Request body for PUT /documents/{id}."""

    title: str = Field(min_length=1, max_length=255)
    content_json: str
    content_text: str

    @field_validator("content_json")
    @classmethod
    def _validate_tiptap_json(cls, v: str) -> str:
        """Ensure content_json is a valid Tiptap doc.

        We don't validate the full ProseMirror schema (that's Tiptap's
        job in the browser). We just check basic structure:
        - parses as JSON
        - is an object
        - has type == "doc"
        - content (if present) is an array
        """
        try:
            obj = json.loads(v)
        except json.JSONDecodeError as exc:
            raise ValueError(f"content_json is not valid JSON: {exc}") from exc

        if not isinstance(obj, dict):
            raise ValueError("content_json must be a JSON object")
        if obj.get("type") != "doc":
            raise ValueError("content_json must have type='doc'")
        if "content" in obj and not isinstance(obj["content"], list):
            raise ValueError("content_json.content must be an array")

        return v
class DocumentRename(BaseModel):
    """Request body for PATCH /documents/{id} — title-only rename."""

    title: str = Field(min_length=1, max_length=255)
    