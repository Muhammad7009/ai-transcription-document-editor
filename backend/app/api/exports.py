"""
Export API endpoints.

  POST /documents/{id}/export                        — generate an export
  GET  /documents/{id}/exports                       — list exports
  GET  /documents/{id}/exports/{export_id}/download  — download a file
"""

import re
import uuid

from fastapi import APIRouter, Body, Depends, HTTPException, status
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models import ExportedFile, User
from app.schemas.export import ExportRequest, ExportedFileResponse
from app.services.document_service import get_document_for_user
from app.services.export_service import (
    ExportError,
    UnsupportedFormat,
    export_document,
    get_absolute_path,
    get_export_file_for_user,
)

router = APIRouter(tags=["exports"])


@router.post(
    "/documents/{document_id}/export",
    response_model=ExportedFileResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_export(
    document_id: uuid.UUID,
    payload: ExportRequest = Body(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ExportedFileResponse:
    """Generate an export for the given document."""
    doc = get_document_for_user(db, current_user, document_id)
    if doc is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found",
        )

    try:
        record = export_document(db, current_user, doc, payload.format)
    except UnsupportedFormat as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
    except ExportError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Export generation failed",
        ) from exc

    return _to_response(record)


@router.get(
    "/documents/{document_id}/exports",
    response_model=list[ExportedFileResponse],
)
def list_exports(
    document_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ExportedFileResponse]:
    """List all exports for the given document."""
    doc = get_document_for_user(db, current_user, document_id)
    if doc is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found",
        )

    stmt = (
        select(ExportedFile)
        .where(ExportedFile.document_id == doc.id)
        .order_by(ExportedFile.created_at.desc())
    )
    records = list(db.execute(stmt).scalars().all())
    return [_to_response(r) for r in records]


@router.get(
    "/documents/{document_id}/exports/{export_id}/download",
)
def download_export(
    document_id: uuid.UUID,
    export_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FileResponse:
    """Download a previously generated export file."""
    # Verify the document belongs to the user (defense in depth)
    doc = get_document_for_user(db, current_user, document_id)
    if doc is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found",
        )

    record = get_export_file_for_user(db, current_user, export_id)
    if record is None or record.document_id != doc.id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Export not found",
        )

    abs_path = get_absolute_path(record)
    if not abs_path.exists():
        raise HTTPException(
            status_code=status.HTTP_410_GONE,
            detail="Export file is no longer available",
        )

    # Filename the user receives
    safe_title = _sanitize_filename(record.original_title)
    download_name = f"{safe_title}.{record.format}"

    return FileResponse(
        path=str(abs_path),
        media_type=_content_type(record.format),
        filename=download_name,
    )


def _to_response(record: ExportedFile) -> ExportedFileResponse:
    return ExportedFileResponse(
        id=record.id,
        document_id=record.document_id,
        format=record.format,
        file_size_bytes=record.file_size_bytes,
        original_title=record.original_title,
        created_at=record.created_at,
        download_url=(
            f"/documents/{record.document_id}"
            f"/exports/{record.id}/download"
        ),
    )


def _sanitize_filename(title: str) -> str:
    """Strip path separators and non-printable from a user-facing
    filename."""
    slug = re.sub(r"[^A-Za-z0-9_\- ]+", "", title).strip()
    slug = re.sub(r"\s+", "-", slug)[:100]
    return slug or "document"


def _content_type(fmt: str) -> str:
    return {
        "txt": "text/plain; charset=utf-8",
        "docx": (
            "application/vnd.openxmlformats-officedocument"
            ".wordprocessingml.document"
        ),
        "pdf": "application/pdf",
    }.get(fmt, "application/octet-stream")