import { useEffect, useState } from "react";
import { Link } from "react-router-dom";

import { listJobs, type TranscriptionJob } from "../api/transcription";

type State =
  | { kind: "loading" }
  | { kind: "loaded"; jobs: TranscriptionJob[] }
  | { kind: "error"; message: string };

export default function History() {
  const [state, setState] = useState<State>({ kind: "loading" });

  useEffect(() => {
    let cancelled = false;

    listJobs()
      .then((jobs) => {
        if (!cancelled) setState({ kind: "loaded", jobs });
      })
      .catch((err) => {
        const message = err instanceof Error ? err.message : String(err);
        if (!cancelled) setState({ kind: "error", message });
      });

    return () => {
      cancelled = true;
    };
  }, []);

  return (
    <main>
      <h1>History</h1>
      <p style={{ fontSize: "0.9rem" }}>
        <Link to="/upload">+ Upload new</Link>
      </p>

      {state.kind === "loading" && <p>Loading…</p>}

      {state.kind === "error" && <p className="error">{state.message}</p>}

      {state.kind === "loaded" && state.jobs.length === 0 && (
        <p style={{ marginTop: "1.5rem", color: "var(--color-muted)" }}>
          No transcriptions yet.{" "}
          <Link to="/upload">Upload your first audio file.</Link>
        </p>
      )}

      {state.kind === "loaded" && state.jobs.length > 0 && (
        <table
          style={{
            width: "100%",
            marginTop: "1.5rem",
            borderCollapse: "collapse",
            fontSize: "0.9rem",
          }}
        >
          <thead>
            <tr style={{ borderBottom: "1px solid var(--color-border)" }}>
              <th style={{ textAlign: "left", padding: "0.5rem" }}>File</th>
              <th style={{ textAlign: "left", padding: "0.5rem" }}>Status</th>
              <th style={{ textAlign: "left", padding: "0.5rem" }}>Language</th>
              <th style={{ textAlign: "left", padding: "0.5rem" }}>Created</th>
              <th style={{ padding: "0.5rem" }} />
            </tr>
          </thead>
          <tbody>
            {state.jobs.map((job) => (
              <tr
                key={job.id}
                style={{ borderBottom: "1px solid var(--color-border)" }}
              >
                <td style={{ padding: "0.5rem" }}>{job.original_filename}</td>
                <td style={{ padding: "0.5rem" }}>
                  <StatusBadge status={job.status} />
                </td>
                <td style={{ padding: "0.5rem" }}>
                  {job.language ?? "—"}
                </td>
                <td style={{ padding: "0.5rem" }}>
                  {formatDate(job.created_at)}
                </td>
                <td style={{ padding: "0.5rem", textAlign: "right" }}>
                  {job.status === "completed" ? (
                    <Link to={`/transcripts/${job.id}`}>View</Link>
                  ) : (
                    <span
                      style={{
                        color: "var(--color-muted)",
                        fontSize: "0.85rem",
                      }}
                    >
                      —
                    </span>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </main>
  );
}

function StatusBadge({ status }: { status: TranscriptionJob["status"] }) {
  const color =
    status === "completed"
      ? "var(--color-ok)"
      : status === "failed"
        ? "var(--color-error)"
        : "var(--color-warn)";

  return <span style={{ color }}>{status}</span>;
}

function formatDate(iso: string): string {
  // created_at is a naive ISO datetime from the backend.
  const d = new Date(iso + "Z"); // treat as UTC
  if (isNaN(d.getTime())) return iso;
  return d.toLocaleString();
}