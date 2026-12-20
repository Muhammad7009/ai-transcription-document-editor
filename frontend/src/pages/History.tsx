import { useEffect, useState } from "react";
import { Link } from "react-router-dom";

import {
  deleteJob,
  listJobs,
  type TranscriptionJob,
} from "../api/transcription";

type State =
  | { kind: "loading" }
  | { kind: "loaded"; jobs: TranscriptionJob[] }
  | { kind: "error"; message: string };

export default function History() {
  const [state, setState] = useState<State>({ kind: "loading" });
  const [deletingId, setDeletingId] = useState<string | null>(null);
  const [deleteError, setDeleteError] = useState<string | null>(null);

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

  async function handleDelete(job: TranscriptionJob) {
    if (deletingId !== null) return;
    const ok = window.confirm(
      `Delete "${job.original_filename}"?\n\n` +
        `This permanently removes the audio file, transcript, ` +
        `editable document, and any exports.\n\n` +
        `This cannot be undone.`,
    );
    if (!ok) return;

    setDeletingId(job.id);
    setDeleteError(null);
    try {
      await deleteJob(job.id);
      if (state.kind === "loaded") {
        setState({
          kind: "loaded",
          jobs: state.jobs.filter((j) => j.id !== job.id),
        });
      }
    } catch (err) {
      const message = err instanceof Error ? err.message : String(err);
      setDeleteError(message);
    } finally {
      setDeletingId(null);
    }
  }

  return (
    <main>
      <h1>History</h1>
      <p style={{ fontSize: "0.9rem" }}>
        <Link to="/upload">+ Upload new</Link>
      </p>

      {state.kind === "loading" && <p>Loading…</p>}

      {state.kind === "error" && <p className="error">{state.message}</p>}

      {deleteError && (
        <p className="error" style={{ marginTop: "0.5rem" }}>
          Delete failed: {deleteError}
        </p>
      )}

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
            {state.jobs.map((job) => {
              const isDeleting = deletingId === job.id;
              const otherDeleting = deletingId !== null && !isDeleting;
              return (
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
                  <td
                    style={{
                      padding: "0.5rem",
                      textAlign: "right",
                      whiteSpace: "nowrap",
                    }}
                  >
                    {job.status === "completed" ? (
                      <Link
                        to={`/transcripts/${job.id}`}
                        style={{ marginRight: "0.75rem" }}
                      >
                        View
                      </Link>
                    ) : null}
                    <button
                      onClick={() => handleDelete(job)}
                      disabled={deletingId !== null}
                      style={{
                        padding: "0.25rem 0.75rem",
                        fontSize: "0.85rem",
                        borderRadius: 4,
                        border: "1px solid var(--color-border)",
                        background: "transparent",
                        color: "var(--color-error)",
                        cursor:
                          deletingId !== null ? "not-allowed" : "pointer",
                        opacity: otherDeleting ? 0.5 : 1,
                      }}
                    >
                      {isDeleting ? "Deleting…" : "Delete"}
                    </button>
                  </td>
                </tr>
              );
            })}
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