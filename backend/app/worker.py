"""
Worker process entry point.

Polls the `transcription_jobs` table for `status='queued'` jobs, claims
them atomically, transcribes them, and writes the result to the
database. Runs forever until SIGTERM/SIGINT.

Start it in the worker container:
    python -m app.worker

Batch 4C uses a stub transcription (see transcription_service). Batch
4D replaces the stub with faster-whisper. The worker code does not
change.
"""

import logging
import os
import signal
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.session import SessionLocal
from app.models import (
    JobStatus,
    Transcript,
    TranscriptSegment,
    TranscriptionJob,
)
from app.services.transcription_service import (
    TRANSCRIPTION_MODEL_NAME,
    TranscriptionError,
    transcribe_audio,
)

log = logging.getLogger("worker")


def _utcnow_naive() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _configure_logging() -> None:
    logging.basicConfig(
        level=os.environ.get("LOG_LEVEL", "INFO"),
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
        stream=sys.stdout,
    )


class Worker:
    """Single-process polling worker."""

    def __init__(
        self,
        db: Session,
        poll_interval: float = 2.0,
    ) -> None:
        self.db = db
        self.poll_interval = poll_interval
        self._running = True

    def stop(self, signum: int, frame: object) -> None:  # noqa: ARG002
        log.info("received signal %s, stopping after current job", signum)
        self._running = False

    # ------------------------------------------------------------------
    # Main loop
    # ------------------------------------------------------------------

    def run_forever(self) -> None:
        log.info(
            "worker starting (poll_interval=%.1fs)", self.poll_interval
        )
        while self._running:
            claimed = self._claim_next_job()
            if claimed is None:
                time.sleep(self.poll_interval)
                continue

            self._process_job(claimed)

        log.info("worker stopped cleanly")

    # ------------------------------------------------------------------
    # Claiming
    # ------------------------------------------------------------------

    def _claim_next_job(self) -> TranscriptionJob | None:
        """Atomically claim the next queued job, or return None.

        Uses `SELECT ... FOR UPDATE SKIP LOCKED` so multiple workers
        (if ever deployed) cannot claim the same job.
        """
        stmt = (
            select(TranscriptionJob)
            .where(TranscriptionJob.status == JobStatus.QUEUED)
            .order_by(TranscriptionJob.created_at.asc())
            .limit(1)
            .with_for_update(skip_locked=True)
        )
        job = self.db.execute(stmt).scalar_one_or_none()

        if job is None:
            self.db.rollback()
            return None

        job.status = JobStatus.TRANSCRIBING
        job.started_at = _utcnow_naive()
        self.db.commit()
        self.db.refresh(job)

        log.info(
            "claimed job id=%s user_id=%s filename=%s",
            job.id,
            job.user_id,
            job.original_filename,
        )
        return job

    # ------------------------------------------------------------------
    # Processing
    # ------------------------------------------------------------------

    def _process_job(self, job: TranscriptionJob) -> None:
        settings = get_settings()
        audio_abs = Path(settings.upload_dir) / job.audio_path

        try:
            result = transcribe_audio(audio_abs, language_hint=job.language)
        except TranscriptionError as exc:
            self._fail_job(job, f"transcription error: {exc}")
            return
        except Exception as exc:  # noqa: BLE001
            log.exception("unexpected error transcribing job %s", job.id)
            self._fail_job(job, f"unexpected error: {exc}")
            return

        self._persist_result(job, result)

    def _persist_result(self, job: TranscriptionJob, result) -> None:
        """Write the transcript and segments, and mark the job complete."""
        transcript = Transcript(
            job_id=job.id,
            user_id=job.user_id,
            language=result.language,
            full_text=result.full_text,
        )
        self.db.add(transcript)
        self.db.flush()  # assign transcript.id

        for idx, seg in enumerate(result.segments):
            self.db.add(
                TranscriptSegment(
                    transcript_id=transcript.id,
                    segment_index=idx,
                    start_ms=seg.start_ms,
                    end_ms=seg.end_ms,
                    text=seg.text,
                    confidence=seg.confidence,
                )
            )

        job.status = JobStatus.COMPLETED
        job.finished_at = _utcnow_naive()
        job.language = result.language
        job.whisper_model = TRANSCRIPTION_MODEL_NAME
        job.error_message = None

        self.db.commit()

        log.info(
            "completed job id=%s segments=%d", job.id, len(result.segments)
        )

    def _fail_job(self, job: TranscriptionJob, message: str) -> None:
        job.status = JobStatus.FAILED
        job.finished_at = _utcnow_naive()
        job.error_message = message[:2000]
        self.db.commit()
        log.warning("failed job id=%s reason=%s", job.id, message[:200])


def main() -> None:
    _configure_logging()

    settings = get_settings()
    poll_interval = float(os.environ.get("WORKER_POLL_INTERVAL", "2.0"))

    log.info(
        "worker booting (app=%s, upload_dir=%s)",
        settings.app_name,
        settings.upload_dir,
    )

    db = SessionLocal()
    worker = Worker(db, poll_interval=poll_interval)

    signal.signal(signal.SIGTERM, worker.stop)
    signal.signal(signal.SIGINT, worker.stop)

    try:
        worker.run_forever()
    finally:
        db.close()


if __name__ == "__main__":
    main()