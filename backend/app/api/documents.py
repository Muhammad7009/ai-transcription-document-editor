"""
Document API endpoints.

Three operations:
  - GET  /documents/{id}                     — fetch by ID
  - PUT  /documents/{id}                     — update content (7D)
  - GET  /transcriptions/{job_id}/document   — get or create for job
"""

import uuid

from fastapi import APIRouter, Body, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models import (
    JobStatus,
    Transcript,
    TranscriptionJob,
    User,
)
from app.schemas.document import DocumentResponse, DocumentRename, DocumentUpdate
from app.services.document_service import (
    DocumentError,
    TranscriptNotFound,
    get_document_for_user,
    get_or_create_for_transcript,
    rename_document,
    update_document,
)

router = APIRouter(tags=["documents"])


@router.get(
    "/documents/{document_id}",
    response_model=DocumentResponse,
)
def get_document_endpoint(
    document_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DocumentResponse:
    """Fetch a document by ID. 404 if not owned by caller."""
    doc = get_document_for_user(db, current_user, document_id)
    if doc is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found",
        )
    return doc


@router.put(
    "/documents/{document_id}",
    response_model=DocumentResponse,
)
def update_document_endpoint(
    document_id: uuid.UUID,
    payload: DocumentUpdate = Body(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DocumentResponse:
    """Update a document's content, title, and plain-text mirror."""
    try:
        doc = update_document(
            db,
            current_user,
            document_id,
            title=payload.title,
            content_json=payload.content_json,
            content_text=payload.content_text,
        )
    except DocumentError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found",
        )
    return doc
@router.patch(
    "/documents/{document_id}",
    response_model=DocumentResponse,
)
def rename_document_endpoint(
    document_id: uuid.UUID,
    payload: DocumentRename = Body(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DocumentResponse:
    """Rename a document — title-only update."""
    try:
        doc = rename_document(
            db,
            current_user,
            document_id,
            title=payload.title,
        )
    except DocumentError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found",
        )
    return doc

@router.get(
    "/transcriptions/{job_id}/document",
    response_model=DocumentResponse,
)
def get_or_create_document_endpoint(
    job_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DocumentResponse:
    """Return the document for a job's transcript, creating if needed."""
    job = db.get(TranscriptionJob, job_id)
    if job is None or job.user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Job not found",
        )
    if job.status != JobStatus.COMPLETED:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Job is not completed yet",
        )

    transcript = db.execute(
        select(Transcript).where(Transcript.job_id == job.id)
    ).scalar_one_or_none()
    if transcript is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Transcript not found for job",
        )

    try:
        doc = get_or_create_for_transcript(db, current_user, transcript.id)
    except TranscriptNotFound:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Transcript not found",
        )
    return doc