"""
Upload endpoint for audio files.

Flow:
  1. Authenticate the caller.
  2. Save the upload to a temp file, enforcing the size limit while
     streaming (do not buffer the entire file in memory).
  3. Probe the temp file with ffprobe.
  4. Normalize to 16 kHz mono WAV under UPLOAD_DIR/{user_id}/{job_id}.wav.
  5. Insert a TranscriptionJob with status='queued'.
  6. Return the job summary.

This handler is intentionally synchronous (def, not async def).
ffprobe and ffmpeg are blocking subprocess calls; FastAPI runs sync
handlers in a threadpool, which is correct here.
"""

import shutil
import tempfile
import uuid
from pathlib import Path
import logging





from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.config import get_settings
from app.db.session import get_db
from app.models import JobStatus, SourceType, TranscriptionJob, User
from app.schemas.transcription import (
    TranscriptResponse,
    TranscriptionJobResponse,
)
from app.services.audio_service import (
    AudioDurationError,
    AudioNormalizationError,
    AudioProbeError,
    normalize_to_wav,
    probe,
)
log = logging.getLogger(__name__)
router = APIRouter(prefix="/transcriptions", tags=["transcriptions"])

CHUNK_SIZE = 1024 * 1024  # 1 MiB


@router.post(
    "/upload",
    response_model=TranscriptionJobResponse,
    status_code=status.HTTP_201_CREATED,
)
def upload_audio(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TranscriptionJobResponse:
    settings = get_settings()
    max_bytes = settings.max_upload_size_mb * 1024 * 1024

    if not file.filename:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Missing filename",
        )

    # Step 1: save to temp file while enforcing size limit.
    tmp = tempfile.NamedTemporaryFile(
        suffix=_safe_suffix(file.filename),
        delete=False,
        dir="/tmp",
    )
    tmp_path = Path(tmp.name)
    total = 0

    try:
        try:
            while True:
                chunk = file.file.read(CHUNK_SIZE)
                if not chunk:
                    break
                total += len(chunk)
                if total > max_bytes:
                    raise HTTPException(
                        status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                        detail=f"File exceeds {settings.max_upload_size_mb} MB",
                    )
                tmp.write(chunk)
        finally:
            tmp.close()

        if total == 0:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Empty file",
            )

        # Step 2: probe.
        try:
            info = probe(tmp_path)
        except AudioDurationError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=str(exc),
            ) from exc
        except AudioProbeError as exc:
            raise HTTPException(
                status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
                detail=f"Unrecognized audio: {exc}",
            ) from exc

        # Step 3: normalize.
        job_id = uuid.uuid4()
        user_dir = Path(settings.upload_dir) / str(current_user.id)
        user_dir.mkdir(parents=True, exist_ok=True)
        final_path = user_dir / f"{job_id}.wav"

        try:
            normalize_to_wav(tmp_path, final_path)
        except AudioNormalizationError as exc:
            # Clean up partial output if any.
            final_path.unlink(missing_ok=True)
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Audio normalization failed",
            ) from exc

        # Step 4: create job row.
        relative_path = str(final_path.relative_to(settings.upload_dir))
        job = TranscriptionJob(
            id=job_id,
            user_id=current_user.id,
            status=JobStatus.QUEUED,
            source_type=SourceType.UPLOAD,
            audio_path=relative_path,
            original_filename=file.filename[:255],
            duration_seconds=info.duration_seconds,
        )
        db.add(job)
        db.commit()
        db.refresh(job)

        return job

    finally:
        # Always remove the temp file, whether success or failure.
        tmp_path.unlink(missing_ok=True)


def _safe_suffix(filename: str) -> str:
    """Return an extension-like suffix from the filename, or empty.

    This is only used to name the temp file. It is NOT used to decide
    whether the file is valid — ffprobe does that.
    """
    name = Path(filename).name
    suffix = Path(name).suffix
    if 2 <= len(suffix) <= 10 and suffix.isascii():
        return suffix.lower()
    return ""
@router.get(
    "/{job_id}",
    response_model=TranscriptionJobResponse,
)
def get_job(
    job_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TranscriptionJobResponse:
    """Return the status of a transcription job owned by the caller."""
    job = db.get(TranscriptionJob, job_id)
    if job is None or job.user_id != current_user.id:
        # Do not distinguish "not found" from "not yours" — leaks
        # information about other users' job existence.
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Job not found",
        )
    return job
@router.get("", response_model=list[TranscriptionJobResponse])
def list_jobs(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[TranscriptionJob]:
    """Return the caller's transcription jobs, newest first."""
    from sqlalchemy import select

    stmt = (
        select(TranscriptionJob)
        .where(TranscriptionJob.user_id == current_user.id)
        .order_by(TranscriptionJob.created_at.desc())
    )
    return list(db.execute(stmt).scalars().all())


@router.get(
    "/{job_id}/transcript",
    response_model=TranscriptResponse,
)
def get_transcript(
    job_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TranscriptResponse:
    """Return the transcript + segments for a completed job.

    Returns 404 if the job doesn't exist, doesn't belong to the
    caller, or has no transcript yet (still queued/transcribing or
    failed).
    """
    from sqlalchemy import select

    from app.models import Transcript

    job = db.get(TranscriptionJob, job_id)
    if job is None or job.user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Job not found",
        )

    transcript = db.execute(
        select(Transcript).where(Transcript.job_id == job.id)
    ).scalar_one_or_none()

    if transcript is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Transcript not available yet",
        )

    return TranscriptResponse(
        transcript_id=transcript.id,
        job_id=job.id,
        language=transcript.language,
        full_text=transcript.full_text,
        segments=transcript.segments,  # sorted by segment_index via ORM order_by
    )
@router.delete("/{job_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_job(
    job_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    """Delete a job and all dependent data.

    Cascades via the DB's ON DELETE CASCADE chain:
      transcription_jobs → transcripts → transcript_segments
                                      → documents → exported_files

    Files (the audio file and any generated exports) are unlinked
    after the DB commit — a rollback must not leave rows pointing at
    deleted files.

    Deletion is allowed in any status, including 'transcribing'. If a
    worker is mid-job for this row, its final status update will fail
    (the row is gone), the worker exits, and --restart=on-failure
    brings it back to poll the next job. The end state is correct:
    the job is gone.
    """
    from pathlib import Path as _Path
    from sqlalchemy import select as _select

    from app.core.config import get_settings
    from app.models import Document, ExportedFile, Transcript

    job = db.get(TranscriptionJob, job_id)
    if job is None or job.user_id != current_user.id:
        # Do not distinguish "not found" from "not yours".
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Job not found",
        )

    settings = get_settings()
    files_to_delete: list[_Path] = []

    # 1. Audio file (path is stored relative to upload_dir on the job row)
    if job.audio_path:
        files_to_delete.append(_Path(settings.upload_dir) / job.audio_path)

    # 2. Export files — query via joins; do NOT load ORM objects into
    # the session (avoids SQLAlchemy cascade surprises with passive_deletes)
    export_rows = db.execute(
        _select(ExportedFile.file_path)
        .join(Document, Document.id == ExportedFile.document_id)
        .join(Transcript, Transcript.id == Document.transcript_id)
        .where(Transcript.job_id == job.id)
    ).all()
    for (file_path,) in export_rows:
        if file_path:
            files_to_delete.append(_Path(settings.export_dir) / file_path)

    # 3. Single DELETE — DB cascades transcript, segments, document, exports
    db.delete(job)
    db.commit()

    # 4. Best-effort file cleanup (post-commit)
    for p in files_to_delete:
        try:
            p.unlink(missing_ok=True)
        except OSError as exc:
            log.warning("failed to delete file %s: %s", p, exc)