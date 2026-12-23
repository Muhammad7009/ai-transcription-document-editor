import { useEffect, useState } from "react";
import { Link } from "react-router-dom";

import { renameDocument } from "../api/document";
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
  const [renamingId, setRenamingId] = useState<string | null>(null);
  const [renameDraft, setRenameDraft] = useState("");
  const [renameSaving, setRenameSaving] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);
  const [searchQuery, setSearchQuery] = useState("");

  const anyBusy = deletingId !== null || renamingId !== null;

  // Search filtering — client-side over the loaded list.
  // Matches document_title (if the doc exists) or the original filename.
  const allJobs = state.kind === "loaded" ? state.jobs : [];
  const trimmedQuery = searchQuery.trim().toLowerCase();
  const filteredJobs = trimmedQuery
    ? allJobs.filter((j) =>
        (j.document_title ?? j.original_filename)
          .toLowerCase()
          .includes(trimmedQuery),
      )
    : allJobs;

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
    if (anyBusy) return;
    const ok = window.confirm(
      `Delete "${job.document_title ?? job.original_filename}"?\n\n` +
        `This permanently removes the audio file, transcript, ` +
        `editable document, and any exports.\n\n` +
        `This cannot be undone.`,
    );
    if (!ok) return;

    setDeletingId(job.id);
    setActionError(null);
    try {
      await deleteJob(job.id);
      setState((prev) =>
        prev.kind === "loaded"
          ? {
              kind: "loaded",
              jobs: prev.jobs.filter((j) => j.id !== job.id),
            }
          : prev,
      );
    } catch (err) {
      const message = err instanceof Error ? err.message : String(err);
      setActionError(`Delete failed: ${message}`);
    } finally {
      setDeletingId(null);
    }
  }

  function startRename(job: TranscriptionJob) {
    if (anyBusy || !job.document_id) return;
    setRenamingId(job.id);
    setRenameDraft(job.document_title ?? job.original_filename);
    setActionError(null);
  }

  function cancelRename() {
    setRenamingId(null);
    setRenameDraft("");
    setActionError(null);
  }

  async function saveRename(job: TranscriptionJob) {
    if (!job.document_id || renameSaving) return;
    const trimmed = renameDraft.trim();
    if (!trimmed) {
      setActionError("Rename failed: title cannot be empty");
      return;
    }
    setRenameSaving(true);
    setActionError(null);
    try {
      const updated = await renameDocument(job.document_id, trimmed);
      setState((prev) =>
        prev.kind === "loaded"
          ? {
              kind: "loaded",
              jobs: prev.jobs.map((j) =>
                j.id === job.id
                  ? { ...j, document_title: updated.title }
                  : j,
              ),
            }
          : prev,
      );
      setRenamingId(null);
      setRenameDraft("");
    } catch (err) {
      const message = err instanceof Error ? err.message : String(err);
      setActionError(`Rename failed: ${message}`);
    } finally {
      setRenameSaving(false);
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

      {actionError && (
        <p className="error" style={{ marginTop: "0.5rem" }}>
          {actionError}
        </p>
      )}

      {state.kind === "loaded" && state.jobs.length === 0 && (
        <p style={{ marginTop: "1.5rem", color: "var(--color-muted)" }}>
          No transcriptions yet.{" "}
          <Link to="/upload">Upload your first audio file.</Link>
        </p>
      )}

      {state.kind === "loaded" && state.jobs.length > 0 && (
        <>
          <div
            style={{
              marginTop: "1.5rem",
              display: "flex",
              alignItems: "center",
              gap: "0.75rem",
              flexWrap: "wrap",
            }}
          >
            <input
              type="search"
              placeholder="Search by title or filename…"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              style={{
                padding: "0.4rem 0.75rem",
                fontSize: "0.9rem",
                border: "1px solid var(--color-border)",
                borderRadius: 4,
                background: "var(--color-bg)",
                color: "var(--color-fg)",
                minWidth: "18rem",
                flex: "1 1 18rem",
                maxWidth: "26rem",
              }}
            />
            {trimmedQuery && (
              <>
                <span
                  style={{
                    fontSize: "0.85rem",
                    color: "var(--color-muted)",
                  }}
                >
                  {filteredJobs.length} of {state.jobs.length}
                </span>
                <button
                  onClick={() => setSearchQuery("")}
                  style={{
                    padding: "0.25rem 0.6rem",
                    fontSize: "0.85rem",
                    borderRadius: 4,
                    border: "1px solid var(--color-border)",
                    background: "transparent",
                    color: "var(--color-fg)",
                    cursor: "pointer",
                  }}
                >
                  Clear
                </button>
              </>
            )}
          </div>

          {filteredJobs.length === 0 ? (
            <p
              style={{
                marginTop: "1.5rem",
                color: "var(--color-muted)",
              }}
            >
              No matches for “{searchQuery.trim()}”.{" "}
              <button
                onClick={() => setSearchQuery("")}
                style={{
                  background: "none",
                  border: "none",
                  color: "var(--color-fg)",
                  textDecoration: "underline",
                  cursor: "pointer",
                  padding: 0,
                  font: "inherit",
                }}
              >
                Clear search
              </button>
            </p>
          ) : (
            <table
              style={{
                width: "100%",
                marginTop: "1rem",
                borderCollapse: "collapse",
                fontSize: "0.9rem",
              }}
            >
              <thead>
                <tr
                  style={{ borderBottom: "1px solid var(--color-border)" }}
                >
                  <th style={{ textAlign: "left", padding: "0.5rem" }}>
                    File
                  </th>
                  <th style={{ textAlign: "left", padding: "0.5rem" }}>
                    Status
                  </th>
                  <th style={{ textAlign: "left", padding: "0.5rem" }}>
                    Language
                  </th>
                  <th style={{ textAlign: "left", padding: "0.5rem" }}>
                    Created
                  </th>
                  <th style={{ padding: "0.5rem" }} />
                </tr>
              </thead>
              <tbody>
                {filteredJobs.map((job) => {
                  const isDeleting = deletingId === job.id;
                  const isRenaming = renamingId === job.id;
                  return (
                    <tr
                      key={job.id}
                      style={{
                        borderBottom: "1px solid var(--color-border)",
                      }}
                    >
                      <td style={{ padding: "0.5rem" }}>
                        {isRenaming ? (
                          <div
                            style={{
                              display: "flex",
                              gap: "0.5rem",
                              alignItems: "center",
                            }}
                          >
                            <input
                              type="text"
                              value={renameDraft}
                              onChange={(e) =>
                                setRenameDraft(e.target.value)
                              }
                              maxLength={255}
                              autoFocus
                              disabled={renameSaving}
                              onKeyDown={(e) => {
                                if (e.key === "Enter") saveRename(job);
                                if (e.key === "Escape") cancelRename();
                              }}
                              style={{
                                padding: "0.25rem 0.5rem",
                                fontSize: "0.9rem",
                                border: "1px solid var(--color-border)",
                                borderRadius: 4,
                                background: "var(--color-bg)",
                                color: "var(--color-fg)",
                                minWidth: "14rem",
                              }}
                            />
                            <button
                              onClick={() => saveRename(job)}
                              disabled={renameSaving}
                              style={{
                                padding: "0.25rem 0.75rem",
                                fontSize: "0.85rem",
                                borderRadius: 4,
                                border: "1px solid var(--color-border)",
                                background: "var(--color-fg)",
                                color: "var(--color-bg)",
                                cursor: renameSaving
                                  ? "not-allowed"
                                  : "pointer",
                                opacity: renameSaving ? 0.5 : 1,
                              }}
                            >
                              {renameSaving ? "Saving…" : "Save"}
                            </button>
                            <button
                              onClick={cancelRename}
                              disabled={renameSaving}
                              style={{
                                padding: "0.25rem 0.75rem",
                                fontSize: "0.85rem",
                                borderRadius: 4,
                                border: "1px solid var(--color-border)",
                                background: "transparent",
                                color: "var(--color-fg)",
                                cursor: renameSaving
                                  ? "not-allowed"
                                  : "pointer",
                                opacity: renameSaving ? 0.5 : 1,
                              }}
                            >
                              Cancel
                            </button>
                          </div>
                        ) : (
                          <div
                            style={{
                              display: "flex",
                              alignItems: "center",
                              gap: "0.5rem",
                            }}
                          >
                            <span>
                              {job.document_title ?? job.original_filename}
                            </span>
                            {job.document_id && (
                              <button
                                onClick={() => startRename(job)}
                                disabled={anyBusy}
                                style={{
                                  padding: "0.15rem 0.5rem",
                                  fontSize: "0.75rem",
                                  borderRadius: 4,
                                  border: "1px solid var(--color-border)",
                                  background: "transparent",
                                  color: "var(--color-muted)",
                                  cursor: anyBusy
                                    ? "not-allowed"
                                    : "pointer",
                                  opacity: anyBusy ? 0.5 : 1,
                                }}
                              >
                                Rename
                              </button>
                            )}
                          </div>
                        )}
                      </td>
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
                          disabled={anyBusy}
                          style={{
                            padding: "0.25rem 0.75rem",
                            fontSize: "0.85rem",
                            borderRadius: 4,
                            border: "1px solid var(--color-border)",
                            background: "transparent",
                            color: "var(--color-error)",
                            cursor: anyBusy ? "not-allowed" : "pointer",
                            opacity: anyBusy && !isDeleting ? 0.5 : 1,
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
        </>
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