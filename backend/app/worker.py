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
from sqlalchemy.exc import OperationalError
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
    def _rollback_safe(self) -> None:
        """Rollback the current transaction, swallowing any error.

        Used in error handlers where a secondary failure (rollback on a
        dead connection) must not mask the original error.
        """
        try:
            self.db.rollback()
        except Exception:
            pass

    def stop(self, signum: int, frame: object) -> None:  # noqa: ARG002
        log.info("received signal %s, stopping after current job", signum)
        self._running = False

    # ------------------------------------------------------------------
    # Main loop
    # ------------- 
        # ------------------------------------------------------------------
    # Boot-time recovery
    # ------------------------------------------------------------------

    def _recover_stale_jobs(self) -> None:
        """Recover jobs left in 'transcribing' from a prior crash.

        A job is stuck in 'transcribing' if the worker was killed
        (SIGKILL, power loss, or OperationalError mid-persist) after
        claiming it. Only one worker runs, so any such job at boot is
        by definition orphaned.

        Recovery decision per stale job:
          - Transcript row exists → transcription finished but the
            status update was lost. Mark completed.
          - No transcript → nothing persisted. Requeue for retry.

        Retries DB access until available (mirrors the claim retry loop).
        """
        while self._running:
            try:
                stale_jobs = self.db.execute(
                    select(TranscriptionJob).where(
                        TranscriptionJob.status == JobStatus.TRANSCRIBING
                    )
                ).scalars().all()
                break
            except OperationalError as exc:
                log.warning(
                    "DB unavailable during boot sweep; retrying in %.1fs: %s",
                    self.poll_interval,
                    exc,
                )
                self._rollback_safe()
                time.sleep(self.poll_interval)
        else:
            return  # _running became False during retry

        if not stale_jobs:
            log.info("boot sweep: no stale jobs to recover")
            return

        recovered_completed = 0
        recovered_requeued = 0

        try:
            for job in stale_jobs:
                transcript = self.db.execute(
                    select(Transcript).where(Transcript.job_id == job.id)
                ).scalar_one_or_none()

                if transcript is not None:
                    job.status = JobStatus.COMPLETED
                    job.finished_at = _utcnow_naive()
                    recovered_completed += 1
                    log.info(
                        "boot sweep: job %s marked completed (transcript exists)",
                        job.id,
                    )
                else:
                    job.status = JobStatus.QUEUED
                    job.started_at = None
                    recovered_requeued += 1
                    log.info(
                        "boot sweep: job %s requeued (no transcript)",
                        job.id,
                    )

            self.db.commit()
            log.warning(
                "boot sweep: recovered %d stale job(s) "
                "(%d completed, %d requeued)",
                recovered_completed + recovered_requeued,
                recovered_completed,
                recovered_requeued,
            )
        except OperationalError as exc:
            log.error("boot sweep: DB error: %s", exc)
            self._rollback_safe()   
    def run_forever(self) -> None:
        log.info(
            "worker starting (poll_interval=%.1fs)", self.poll_interval
        )
        self._recover_stale_jobs()

        while self._running:
            try:
                claimed = self._claim_next_job()
            except OperationalError as exc:
                log.warning(
                    "database unavailable while claiming job; "
                    "retrying in %.1fs: %s",
                    self.poll_interval,
                    exc,
                )
                self._rollback_safe()
                time.sleep(self.poll_interval)
                continue

            if claimed is None:
                time.sleep(self.poll_interval)
                continue

            try:
                self._process_job(claimed)
            except OperationalError:
                # DB dropped mid-job. Worker exits → Podman restarts it
                # → boot sweep on next start recovers the stuck job.
                log.warning(
                    "DB unavailable while processing job %s; worker will restart",
                    claimed.id,
                )
                self._rollback_safe()
                raise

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

        # Run diarization if enabled. Failure is non-fatal: we log
        # and continue without speaker labels.
        diar_segments = None
        if settings.diarization_enabled:
            try:
                from app.services.diarization_service import diarize

                diar_segments = diarize(audio_abs)
                log.info(
                    "diarization produced %d speaker segments",
                    len(diar_segments),
                )
            except Exception as exc:  # noqa: BLE001
                log.warning(
                    "diarization failed for job %s: %s", job.id, exc
                )
                diar_segments = None

        try:
            self._persist_result(job, result, diar_segments)
        except OperationalError:
            # DB unavailable mid-persist — leave the job in 'transcribing';
            # the boot sweep at next restart will requeue it.
            self._rollback_safe()
            raise
        except Exception as exc:  # noqa: BLE001
            log.exception(
                "unexpected error persisting job %s", job.id
            )
            self._rollback_safe()
            self._fail_job(job, f"persist error: {exc}")
    def _persist_result(
        self,
        job: TranscriptionJob,
        result,
        diar_segments=None,
    ) -> None:
        """Write the transcript and segments, and mark the job complete."""
        transcript = Transcript(
            job_id=job.id,
            user_id=job.user_id,
            language=result.language,
            full_text=result.full_text,
        )
        self.db.add(transcript)
        self.db.flush()

        for idx, seg in enumerate(result.segments):
            speaker = _match_speaker(
                seg.start_ms, seg.end_ms, diar_segments
            )
            self.db.add(
                TranscriptSegment(
                    transcript_id=transcript.id,
                    segment_index=idx,
                    start_ms=seg.start_ms,
                    end_ms=seg.end_ms,
                    text=seg.text,
                    speaker_label=speaker,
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
            "completed job id=%s segments=%d",
            job.id,
            len(result.segments),
        )

    def _fail_job(self, job: TranscriptionJob, message: str) -> None:
        job.status = JobStatus.FAILED
        job.finished_at = _utcnow_naive()
        job.error_message = message[:2000]
        self.db.commit()
        log.warning("failed job id=%s reason=%s", job.id, message[:200])

def _match_speaker(
    seg_start_ms: int,
    seg_end_ms: int,
    diar_segments,
) -> str | None:
    """Return the speaker whose diarization segment overlaps most with
    the given transcript segment. Returns None if no diarization data
    or no overlap."""
    if not diar_segments:
        return None

    best_overlap = 0
    best_speaker = None

    for d in diar_segments:
        overlap_start = max(seg_start_ms, d.start_ms)
        overlap_end = min(seg_end_ms, d.end_ms)
        overlap = max(0, overlap_end - overlap_start)
        if overlap > best_overlap:
            best_overlap = overlap
            best_speaker = d.speaker

    return best_speaker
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