/**
 * Real editor page. Loads (or creates) the document for a transcript,
 * renders the Tiptap editor with its content.
 *
 * Batch 7C: read and display. Save is 7D.
 */

import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";

import { getOrCreateForJob, type DocumentResponse } from "../api/document";
import TiptapEditor from "../components/editor/TiptapEditor";

type State =
  | { kind: "loading" }
  | { kind: "ready"; document: DocumentResponse; dirty: boolean }
  | { kind: "error"; message: string };

export default function DocumentPage() {
  const { transcriptId } = useParams<{ transcriptId: string }>();
  const [state, setState] = useState<State>({ kind: "loading" });

  useEffect(() => {
    if (!transcriptId) {
      setState({ kind: "error", message: "Missing transcript ID" });
      return;
    }

    let cancelled = false;

    getOrCreateForJob(transcriptId)
      .then((doc) => {
        if (!cancelled) {
          setState({ kind: "ready", document: doc, dirty: false });
        }
      })
      .catch((err) => {
        const message = err instanceof Error ? err.message : String(err);
        if (!cancelled) setState({ kind: "error", message });
      });

    return () => {
      cancelled = true;
    };
  }, [transcriptId]);

  return (
    <main>
      <p style={{ fontSize: "0.9rem" }}>
        <Link to={`/transcripts/${transcriptId}`}>
          ← Back to transcript
        </Link>
      </p>

      {state.kind === "loading" && <p>Loading document…</p>}

      {state.kind === "error" && (
        <div>
          <h1>Error</h1>
          <p className="error">{state.message}</p>
        </div>
      )}

      {state.kind === "ready" && (
        <>
          <h1 style={{ marginBottom: "0.25rem" }}>
            {state.document.title}
          </h1>
          <p
            style={{
              color: "var(--color-muted)",
              fontSize: "0.9rem",
              marginTop: 0,
              marginBottom: "1.5rem",
            }}
          >
            {state.dirty ? (
              <span style={{ color: "var(--color-warn)" }}>
                Unsaved changes
              </span>
            ) : (
              <>Saved</>
            )}
          </p>

          <TiptapEditor
            initialContent={JSON.parse(state.document.content_json)}
            onChange={() => {
              if (state.kind === "ready" && !state.dirty) {
                setState({ ...state, dirty: true });
              }
            }}
          />

          <p
            style={{
              marginTop: "1rem",
              fontSize: "0.85rem",
              color: "var(--color-muted)",
            }}
          >
            Editing is enabled. Save arrives in Batch 7D.
          </p>
        </>
      )}
    </main>
  );
}