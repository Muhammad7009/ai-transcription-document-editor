import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";

import {
  getJob,
  getTranscript,
  type TranscriptResponse,
  type TranscriptionJob,
} from "../api/transcription";
import SpeakerBadge from "../components/SpeakerBadge";

type State =
  | { kind: "loading" }
  | { kind: "ready"; transcript: TranscriptResponse; job: TranscriptionJob }
  | { kind: "not-ready"; job: TranscriptionJob }
  | { kind: "error"; message: string };

export default function Transcript() {
  const { id } = useParams<{ id: string }>();
  const [state, setState] = useState<State>({ kind: "loading" });

  useEffect(() => {
    if (!id) {
      setState({ kind: "error", message: "Missing transcript ID" });
      return;
    }

    let cancelled = false;

    (async () => {
      try {
        const job = await getJob(id);

        if (job.status !== "completed") {
          if (!cancelled) setState({ kind: "not-ready", job });
          return;
        }

        const transcript = await getTranscript(id);
        if (!cancelled) {
          setState({ kind: "ready", transcript, job });
        }
      } catch (err) {
        const message = err instanceof Error ? err.message : String(err);
        if (!cancelled) setState({ kind: "error", message });
      }
    })();

    return () => {
      cancelled = true;
    };
  }, [id]);

  return (
    <main>
      <p style={{ fontSize: "0.9rem" }}>
        <Link to="/history">← Back to history</Link>
      </p>

      {state.kind === "loading" && <p>Loading…</p>}

      {state.kind === "error" && <p className="error">{state.message}</p>}

      {state.kind === "not-ready" && (
        <div>
          <h1>Not ready</h1>
          <p>
            This job is currently{" "}
            <code>{state.job.status}</code>{" "}
            {state.job.status === "failed" && (
              <>— {state.job.error_message ?? "unknown error"}</>
            )}
            .
          </p>
        </div>
      )}

      {state.kind === "ready" && (
        <>
          <h1 style={{ marginBottom: "0.25rem" }}>
            {state.job.original_filename}
          </h1>
          <p
            style={{
              color: "var(--color-muted)",
              fontSize: "0.9rem",
              marginTop: 0,
            }}
          >
            {state.transcript.segments.length} segments ·{" "}
            {formatDuration(state.job.duration_seconds)} · Language:{" "}
            <code>{state.transcript.language}</code>
          </p>
          <p style={{ marginTop: "0.75rem" }}>
            <Link to={`/documents/${state.job.id}`}>
              ✏️ Open in editor →
            </Link>
          </p>

          <section style={{ marginTop: "1.5rem" }}>
            {state.transcript.segments.length === 0 ? (
              <p style={{ color: "var(--color-muted)" }}>
                No speech detected in this audio. (The file may have been
                silent, or contain only music/noise.)
              </p>
            ) : (
              state.transcript.segments.map((seg) => (
                <div
                  key={seg.segment_index}
                  style={{
                    display: "grid",
                    gridTemplateColumns: "5rem 1fr",
                    gap: "0.75rem",
                    padding: "0.5rem 0",
                    borderTop: "1px solid var(--color-border)",
                  }}
                >
                  <span
                    style={{
                      fontFamily:
                        'ui-monospace, "SFMono-Regular", Menlo, monospace',
                      fontSize: "0.85rem",
                      color: "var(--color-muted)",
                    }}
                  >
                    {formatTimestamp(seg.start_ms)}
                  </span>
                  <span>
                    {seg.speaker_label && (
                      <SpeakerBadge speaker={seg.speaker_label} />
                    )}
                    {seg.text}
                  </span>
                </div>
              ))
            )}
          </section>
        </>
      )}
    </main>
  );
}

function formatTimestamp(ms: number): string {
  const totalSec = Math.floor(ms / 1000);
  const minutes = Math.floor(totalSec / 60);
  const seconds = totalSec % 60;
  return `${minutes}:${seconds.toString().padStart(2, "0")}`;
}

function formatDuration(seconds: number | null): string {
  if (seconds === null) return "—";
  const mins = Math.floor(seconds / 60);
  const secs = Math.round(seconds % 60);
  return `${mins}:${secs.toString().padStart(2, "0")}`;
}