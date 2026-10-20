/**
 * Shared display for a transcription job's progress.
 *
 * Handles three phases:
 *   - uploading: show progress bar
 *   - processing: poll /transcriptions/{id} every 2s until done
 *   - done/failed: show outcome + link to transcript
 *
 * Used by both Upload and Record pages.
 */

import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";

import {
  getJob,
  type TranscriptionJob,
} from "../api/transcription";

const POLL_INTERVAL_MS = 2000;

interface UploadingProps {
  onReset?: () => void;
  kind: "uploading";
  filename: string;
  loaded: number;
  total: number;
}

interface ProcessingProps {
    onReset?: () => void;
  kind: "processing";
  job: TranscriptionJob;
}

interface DoneProps {
  kind: "done";
  job: TranscriptionJob;
  onReset: () => void;
}

interface FailedProps {
  kind: "failed";
  job: TranscriptionJob;
  onReset: () => void;
}

type Props = UploadingProps | ProcessingProps | DoneProps | FailedProps;

export function UploadingPanel({ filename, loaded, total }: {
  filename: string;
  loaded: number;
  total: number;
}) {
  return (
    <div style={{ marginTop: "1.5rem" }}>
      <p>
        Uploading <strong>{filename}</strong>…
      </p>
      <progress
        value={loaded}
        max={total}
        style={{ width: "100%", height: 12 }}
      />
      <p style={{ fontSize: "0.85rem", color: "var(--color-muted)" }}>
        {formatBytes(loaded)} / {formatBytes(total)}
      </p>
    </div>
  );
}

export function JobStatusPanel(props: Props) {
  const [job, setJob] = useState<TranscriptionJob | null>(
    props.kind === "processing"
      ? props.job
      : props.kind === "done" || props.kind === "failed"
        ? props.job
        : null,
  );
  const [phase, setPhase] = useState<"processing" | "done" | "failed">(
    props.kind === "processing"
      ? "processing"
      : props.kind === "done"
        ? "done"
        : "failed",
  );
  const pollRef = useRef<number | null>(null);

  useEffect(() => {
    return () => {
      if (pollRef.current !== null) {
        window.clearInterval(pollRef.current);
      }
    };
  }, []);

  useEffect(() => {
    if (props.kind !== "processing" || !job) return;

    pollRef.current = window.setInterval(async () => {
      try {
        const updated = await getJob(job.id);
        if (updated.status === "completed") {
          if (pollRef.current !== null) {
            window.clearInterval(pollRef.current);
            pollRef.current = null;
          }
          setJob(updated);
          setPhase("done");
        } else if (updated.status === "failed") {
          if (pollRef.current !== null) {
            window.clearInterval(pollRef.current);
            pollRef.current = null;
          }
          setJob(updated);
          setPhase("failed");
        } else {
          setJob(updated);
        }
      } catch (err) {
        console.warn("poll failed:", err);
      }
    }, POLL_INTERVAL_MS);

    return () => {
      if (pollRef.current !== null) {
        window.clearInterval(pollRef.current);
        pollRef.current = null;
      }
    };
  }, [props.kind, job?.id]);

  if (props.kind === "uploading") {
    return <UploadingPanel {...props} />;
  }

  if (phase === "processing" && job) {
    return (
      <div style={{ marginTop: "1.5rem" }}>
        <p>
          Processing <strong>{job.original_filename}</strong>…
        </p>
        <p style={{ fontSize: "0.9rem", color: "var(--color-muted)" }}>
          Status: <code>{job.status}</code>
        </p>
      </div>
    );
  }

  if (phase === "done" && job) {
    return (
      <div style={{ marginTop: "1.5rem" }}>
        <p>
          Transcription of <strong>{job.original_filename}</strong> is ready.
        </p>
        <p style={{ fontSize: "0.9rem", color: "var(--color-muted)" }}>
          Language: <code>{job.language ?? "—"}</code> · Duration:{" "}
          {job.duration_seconds?.toFixed(1) ?? "—"}s
        </p>
        <p style={{ marginTop: "1rem" }}>
          <Link to={`/transcripts/${job.id}`}>View transcript →</Link>
        </p><div>
        { props.onReset && (
          <button onClick={props.onReset} style={{ marginTop: "1rem" }}>
            Start over
          </button>
        )}</div>
      </div>
    );
  }

  if (phase === "failed" && job) {
    return (
      <div style={{ marginTop: "1.5rem" }}>
        <p className="error">
          Transcription of <strong>{job.original_filename}</strong> failed.
        </p>
        {job.error_message && (
          <p style={{ fontSize: "0.85rem", color: "var(--color-muted)" }}>
            {job.error_message}
          </p>
        )}
        <button onClick={props.onReset} style={{ marginTop: "1rem" }}>
          Try again
        </button>
      </div>
    );
  }

  return null;
}

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}