import { useEffect, useRef, useState, type ChangeEvent, type DragEvent } from "react";
import { Link } from "react-router-dom";

import {
  getJob,
  uploadAudio,
  type TranscriptionJob,
} from "../api/transcription";

const MAX_SIZE_MB = 200;
const POLL_INTERVAL_MS = 2000;

type UploadState =
  | { kind: "idle" }
  | { kind: "uploading"; file: File; loaded: number; total: number }
  | { kind: "processing"; job: TranscriptionJob }
  | { kind: "done"; job: TranscriptionJob }
  | { kind: "failed"; job: TranscriptionJob }
  | { kind: "error"; message: string };

export default function Upload() {
  const [state, setState] = useState<UploadState>({ kind: "idle" });
  const [dragging, setDragging] = useState(false);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const pollRef = useRef<number | null>(null);

  // Cleanup polling on unmount
  useEffect(() => {
    return () => {
      if (pollRef.current !== null) {
        window.clearInterval(pollRef.current);
      }
    };
  }, []);

  function startPolling(jobId: string) {
    // Clear any existing poller before starting a new one
    if (pollRef.current !== null) {
      window.clearInterval(pollRef.current);
    }

    pollRef.current = window.setInterval(async () => {
      try {
        const job = await getJob(jobId);
        if (job.status === "completed") {
          if (pollRef.current !== null) {
            window.clearInterval(pollRef.current);
            pollRef.current = null;
          }
          setState({ kind: "done", job });
        } else if (job.status === "failed") {
          if (pollRef.current !== null) {
            window.clearInterval(pollRef.current);
            pollRef.current = null;
          }
          setState({ kind: "failed", job });
        } else {
          setState({ kind: "processing", job });
        }
      } catch (err) {
        // Network blip — keep trying next interval
        console.warn("poll failed:", err);
      }
    }, POLL_INTERVAL_MS);
  }

  async function handleFile(file: File) {
    if (file.size > MAX_SIZE_MB * 1024 * 1024) {
      setState({
        kind: "error",
        message: `File exceeds ${MAX_SIZE_MB} MB limit`,
      });
      return;
    }

    setState({ kind: "uploading", file, loaded: 0, total: file.size });

    try {
      const job = await uploadAudio(file, (loaded, total) => {
        setState({ kind: "uploading", file, loaded, total });
      });
      setState({ kind: "processing", job });
      startPolling(job.id);
    } catch (err) {
      const message = err instanceof Error ? err.message : String(err);
      setState({ kind: "error", message });
    }
  }

  function onFileChange(e: ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (file) {
      void handleFile(file);
    }
    // Reset input so selecting the same file again re-fires
    e.target.value = "";
  }

  function onDrop(e: DragEvent<HTMLDivElement>) {
    e.preventDefault();
    setDragging(false);
    const file = e.dataTransfer.files?.[0];
    if (file) {
      void handleFile(file);
    }
  }

  function reset() {
    if (pollRef.current !== null) {
      window.clearInterval(pollRef.current);
      pollRef.current = null;
    }
    setState({ kind: "idle" });
  }

  return (
    <main>
      <h1>Upload audio</h1>
      <p style={{ color: "var(--color-muted)", fontSize: "0.9rem" }}>
        Supported formats include WAV, MP3, M4A, OGG, and WebM. Max{" "}
        {MAX_SIZE_MB} MB per file.
      </p>

      {(state.kind === "idle" || state.kind === "error") && (
        <>
          <div
            onDragOver={(e) => {
              e.preventDefault();
              setDragging(true);
            }}
            onDragLeave={() => setDragging(false)}
            onDrop={onDrop}
            onClick={() => fileInputRef.current?.click()}
            style={{
              border: `2px dashed ${dragging ? "var(--color-fg)" : "var(--color-border)"}`,
              borderRadius: 8,
              padding: "2.5rem 1rem",
              textAlign: "center",
              cursor: "pointer",
              marginTop: "1rem",
            }}
          >
            <p style={{ margin: 0 }}>
              Drag &amp; drop a file, or click to select.
            </p>
          </div>
          <input
            ref={fileInputRef}
            type="file"
            accept="audio/*"
            style={{ display: "none" }}
            onChange={onFileChange}
          />
          {state.kind === "error" && (
            <p className="error" style={{ marginTop: "1rem" }}>
              {state.message}
            </p>
          )}
        </>
      )}

      {state.kind === "uploading" && (
        <div style={{ marginTop: "1.5rem" }}>
          <p>
            Uploading <strong>{state.file.name}</strong>…
          </p>
          <progress
            value={state.loaded}
            max={state.total}
            style={{ width: "100%", height: 12 }}
          />
          <p style={{ fontSize: "0.85rem", color: "var(--color-muted)" }}>
            {formatBytes(state.loaded)} / {formatBytes(state.total)}
          </p>
        </div>
      )}

      {state.kind === "processing" && (
        <div style={{ marginTop: "1.5rem" }}>
          <p>
            Processing <strong>{state.job.original_filename}</strong>…
          </p>
          <p style={{ fontSize: "0.9rem", color: "var(--color-muted)" }}>
            Status: <code>{state.job.status}</code>
          </p>
        </div>
      )}

      {state.kind === "done" && (
        <div style={{ marginTop: "1.5rem" }}>
          <p>
            Transcription of <strong>{state.job.original_filename}</strong> is
            ready.
          </p>
          <p style={{ fontSize: "0.9rem", color: "var(--color-muted)" }}>
            Language: <code>{state.job.language ?? "—"}</code> · Duration:{" "}
            {state.job.duration_seconds?.toFixed(1) ?? "—"}s
          </p>
          <p style={{ marginTop: "1rem" }}>
            <Link to={`/transcripts/${state.job.id}`}>
              View transcript →
            </Link>
          </p>
          <button onClick={reset} style={{ marginTop: "1rem" }}>
            Upload another
          </button>
        </div>
      )}

      {state.kind === "failed" && (
        <div style={{ marginTop: "1.5rem" }}>
          <p className="error">
            Transcription of <strong>{state.job.original_filename}</strong>{" "}
            failed.
          </p>
          {state.job.error_message && (
            <p style={{ fontSize: "0.85rem", color: "var(--color-muted)" }}>
              {state.job.error_message}
            </p>
          )}
          <button onClick={reset} style={{ marginTop: "1rem" }}>
            Try another file
          </button>
        </div>
      )}
    </main>
  );
}

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}