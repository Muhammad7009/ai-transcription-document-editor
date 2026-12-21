"""
Document business logic: creation, projection, retrieval.

The projection converts a completed Transcript (with its segments) into
a Tiptap JSON document suitable for the rich-text editor. It is a
one-time operation: once a Document exists for a transcript, further
calls return that document without re-projecting.

Projection format:
  - Each TranscriptSegment becomes a paragraph.
  - Speaker label (if present) becomes a bold prefix followed by a line break.
  - Timestamp becomes an italic annotation before the text.
  - Empty segments (no text) are skipped.
  - If no segments exist, a single placeholder paragraph is inserted.
"""

import json
import logging
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Document, Transcript, TranscriptSegment, User

log = logging.getLogger(__name__)


class DocumentError(Exception):
    """Base class for document errors."""


class TranscriptNotFound(DocumentError):
    """No transcript exists for the given job or user."""


def get_or_create_for_transcript(
    db: Session,
    user: User,
    transcript_id: uuid.UUID,
) -> Document:
    """Return the document for a transcript, creating it if needed.

    Raises TranscriptNotFound if the transcript doesn't exist or
    doesn't belong to the user.
    """
    # Ownership check
    transcript = db.execute(
        select(Transcript).where(
            Transcript.id == transcript_id,
            Transcript.user_id == user.id,
        )
    ).scalar_one_or_none()

    if transcript is None:
        raise TranscriptNotFound(f"transcript {transcript_id} not found")

    # Return existing if present
    existing = db.execute(
        select(Document).where(Document.transcript_id == transcript.id)
    ).scalar_one_or_none()
    if existing is not None:
        return existing

    # Create new
    return _create_document(db, user, transcript)


def get_document_for_user(
    db: Session,
    user: User,
    document_id: uuid.UUID,
) -> Document | None:
    """Return the document by ID if it belongs to the user, else None."""
    return db.execute(
        select(Document).where(
            Document.id == document_id,
            Document.user_id == user.id,
        )
    ).scalar_one_or_none()


# ----------------------------------------------------------------------
# Projection
# ----------------------------------------------------------------------

def _create_document(
    db: Session,
    user: User,
    transcript: Transcript,
) -> Document:
    """Project a transcript into a document and persist it."""
    segments = db.execute(
        select(TranscriptSegment)
        .where(TranscriptSegment.transcript_id == transcript.id)
        .order_by(TranscriptSegment.segment_index)
    ).scalars().all()

    content_json_obj, content_text = _project_segments(segments)
    content_json = json.dumps(content_json_obj)

    # Default title from the job's original filename
    title = _default_title(transcript)

    doc = Document(
        user_id=user.id,
        transcript_id=transcript.id,
        title=title[:255],
        content_json=content_json,
        content_text=content_text,
    )
    db.add(doc)
    db.commit()
    db.refresh(doc)

    log.info(
        "created document %s for transcript %s (%d segments, %d chars)",
        doc.id,
        transcript.id,
        len(segments),
        len(content_text),
    )
    return doc


def _default_title(transcript: Transcript) -> str:
    """Derive a default title from the job's filename."""
    job = transcript.job
    if job is not None and job.original_filename:
        # Strip extension
        name = job.original_filename.rsplit(".", 1)[0]
        return name or "Untitled transcript"
    return "Untitled transcript"


def _project_segments(
    segments: list[TranscriptSegment],
) -> tuple[dict, str]:
    """Convert segments to a Tiptap JSON object and plain text.

    Returns (json_obj, plain_text).
    """
    content_nodes: list[dict] = []
    text_parts: list[str] = []

    for seg in segments:
        if not seg.text or not seg.text.strip():
            continue  # skip empty segments

        # Build paragraph content
        para_content: list[dict] = []

        # Speaker prefix (bold) if present
        if seg.speaker_label:
            para_content.append({
                "type": "text",
                "marks": [{"type": "bold"}],
                "text": f"{_format_speaker(seg.speaker_label)}: ",
            })

        # Timestamp (italic) as prefix
        para_content.append({
            "type": "text",
            "marks": [{"type": "italic"}],
            "text": f"[{_format_timestamp(seg.start_ms)}] ",
        })

        # Body text
        para_content.append({"type": "text", "text": seg.text})

        content_nodes.append({
            "type": "paragraph",
            "content": para_content,
        })

        # Plain text accumulation
        prefix = ""
        if seg.speaker_label:
            prefix += f"{_format_speaker(seg.speaker_label)}: "
        prefix += f"[{_format_timestamp(seg.start_ms)}] "
        text_parts.append(prefix + seg.text)

    # Empty transcript → placeholder
    if not content_nodes:
        content_nodes.append({
            "type": "paragraph",
            "content": [
                {
                    "type": "text",
                    "text": "This transcript has no recognized speech.",
                }
            ],
        })
        text_parts.append("This transcript has no recognized speech.")

    doc_obj = {"type": "doc", "content": content_nodes}
    plain_text = "\n\n".join(text_parts)
    return doc_obj, plain_text


def _format_speaker(raw: str) -> str:
    """SPEAKER_00 → Speaker 1."""
    if raw.startswith("SPEAKER_"):
        try:
            n = int(raw.split("_")[1]) + 1
            return f"Speaker {n}"
        except (ValueError, IndexError):
            return raw
    return raw


def _format_timestamp(ms: int) -> str:
    """123456 → 2:03."""
    total_sec = ms // 1000
    minutes = total_sec // 60
    seconds = total_sec % 60
    return f"{minutes}:{seconds:02d}"
def update_document(
    db: Session,
    user: User,
    document_id: uuid.UUID,
    title: str,
    content_json: str,
    content_text: str,
) -> Document:
    """Update an existing document. Ownership is enforced.

    Raises DocumentError if the document doesn't exist or isn't owned
    by the user.
    """
    doc = get_document_for_user(db, user, document_id)
    if doc is None:
        raise DocumentError(f"document {document_id} not found")

    doc.title = title
    doc.content_json = content_json
    doc.content_text = content_text
    db.commit()
    db.refresh(doc)

    log.info(
        "updated document %s (%d bytes JSON, %d chars text)",
        doc.id,
        len(content_json),
        len(content_text),
    )
    return doc
def rename_document(
    db: Session,
    user: User,
    document_id: uuid.UUID,
    title: str,
) -> Document:
    """Update only a document's title. Ownership enforced.

    Raises DocumentError if the document doesn't exist or isn't owned.
    """
    doc = get_document_for_user(db, user, document_id)
    if doc is None:
        raise DocumentError(f"document {document_id} not found")

    doc.title = title
    db.commit()
    db.refresh(doc)

    log.info("renamed document %s -> %r", doc.id, title)
    return doc