"""
Document export service.

Generates a file from a Document in a requested format, stores it
on disk under EXPORT_DIR/{user_id}/, and records metadata in the
exported_files table.

Currently supports TXT. DOCX and PDF arrive in Batches 8B and 8C.

The export is generated synchronously in the request. TXT is
essentially free; DOCX/PDF take <2s for a typical transcript.
"""

import logging
import os
import uuid
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import Document, ExportedFile, User


log = logging.getLogger(__name__)


class ExportError(Exception):
    """Base class for export errors."""


class UnsupportedFormat(ExportError):
    """The requested format is not implemented."""


SUPPORTED_FORMATS = {"txt"}  # will grow: "docx", "pdf"


def export_document(
    db: Session,
    user: User,
    document: Document,
    fmt: str,
) -> ExportedFile:
    """Generate an export, save to disk, return metadata.

    Raises UnsupportedFormat if the format isn't implemented yet.
    """
    fmt = fmt.lower().strip()
    if fmt not in SUPPORTED_FORMATS:
        raise UnsupportedFormat(
            f"format '{fmt}' not yet supported; "
            f"available: {sorted(SUPPORTED_FORMATS)}"
        )

    settings = get_settings()

    # 1. Generate content
    content_bytes = _generate_txt(document)

    # 2. Compute file path
    export_id = uuid.uuid4()
    user_dir = Path(settings.export_dir) / str(user.id)
    user_dir.mkdir(parents=True, exist_ok=True)
    filename = f"{export_id}.{fmt}"
    full_path = user_dir / filename

    # 3. Write
    try:
        full_path.write_bytes(content_bytes)
        os.chmod(full_path, 0o600)
    except OSError as exc:
        raise ExportError(f"failed to write export file: {exc}") from exc

    # 4. Persist metadata
    relative_path = str(full_path.relative_to(settings.export_dir))
    record = ExportedFile(
        id=export_id,
        document_id=document.id,
        user_id=user.id,
        format=fmt,
        file_path=relative_path,
        file_size_bytes=len(content_bytes),
        original_title=document.title[:255],
    )
    db.add(record)
    db.commit()
    db.refresh(record)

    log.info(
        "exported document %s as %s (%d bytes) -> %s",
        document.id,
        fmt,
        len(content_bytes),
        relative_path,
    )
    return record


def get_export_file_for_user(
    db: Session,
    user: User,
    export_id: uuid.UUID,
) -> ExportedFile | None:
    """Return the ExportedFile if it exists and belongs to the user."""
    return db.execute(
        select(ExportedFile).where(
            ExportedFile.id == export_id,
            ExportedFile.user_id == user.id,
        )
    ).scalar_one_or_none()


def get_absolute_path(export: ExportedFile) -> Path:
    """Return the absolute filesystem path of the export file."""
    settings = get_settings()
    return Path(settings.export_dir) / export.file_path


# ----------------------------------------------------------------------
# Format generators
# ----------------------------------------------------------------------

def _generate_txt(document: Document) -> bytes:
    """TXT export: title + blank line + content_text.

    The TXT is intentionally simple. Speaker labels and timestamps
    are already embedded in content_text by the projection in
    document_service.py.
    """
    title = document.title.strip() or "Untitled"
    body = document.content_text.strip()

    if body:
        text = f"{title}\n{'=' * len(title)}\n\n{body}\n"
    else:
        text = f"{title}\n{'=' * len(title)}\n\n(empty document)\n"

    return text.encode("utf-8")