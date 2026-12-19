/**
 * Real editor page with save/reopen persistence.
 */

import { useEffect, useRef, useState } from "react";
import { Link, useParams } from "react-router-dom";

import {
  getOrCreateForJob,
  saveDocument,
  type DocumentResponse,
} from "../api/document";
import TiptapEditor from "../components/editor/TiptapEditor";
import {
  exportAndDownload,
  type ExportFormat,
} from "../api/exports";

type State =
  | { kind: "loading" }
  | {
      kind: "ready";
      document: DocumentResponse;
      title: string;
      currentJson: string;
      currentText: string;
      dirty: boolean;
      saving: boolean;
      saveError: string | null;
    }
  | { kind: "error"; message: string };

export default function DocumentPage() {
  const { transcriptId } = useParams<{ transcriptId: string }>();
  const [state, setState] = useState<State>({ kind: "loading" });
  const [exporting, setExporting] = useState<ExportFormat | null>(null);
  const [exportError, setExportError] = useState<string | null>(null);

  // Refs to keep current values accessible inside event listeners
  const titleRef = useRef<string>("");
  const jsonRef = useRef<string>("");
  const textRef = useRef<string>("");
  const dirtyRef = useRef<boolean>(false);

  // Sync refs with state when in "ready"
  useEffect(() => {
    if (state.kind === "ready") {
      titleRef.current = state.title;
      jsonRef.current = state.currentJson;
      textRef.current = state.currentText;
      dirtyRef.current = state.dirty;
    }
  }, [state]);

  // Load or create document
  useEffect(() => {
    if (!transcriptId) {
      setState({ kind: "error", message: "Missing transcript ID" });
      return;
    }

    let cancelled = false;

    getOrCreateForJob(transcriptId)
      .then((doc) => {
        if (!cancelled) {
          setState({
            kind: "ready",
            document: doc,
            title: doc.title,
            currentJson: doc.content_json,
            currentText: doc.content_text,
            dirty: false,
            saving: false,
            saveError: null,
          });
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

  // beforeunload: warn if dirty
  useEffect(() => {
    function handler(e: BeforeUnloadEvent) {
      if (dirtyRef.current) {
        e.preventDefault();
        e.returnValue = "";
      }
    }
    window.addEventListener("beforeunload", handler);
    return () => window.removeEventListener("beforeunload", handler);
  }, []);

  // Ctrl+S / Cmd+S keyboard shortcut
  useEffect(() => {
    function handler(e: KeyboardEvent) {
      if ((e.ctrlKey || e.metaKey) && e.key === "s") {
        e.preventDefault();
        void handleSave();
      }
    }
    window.addEventListener("keydown", handler);
    return () => window.removeEventListener("keydown", handler);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  async function handleSave() {
    if (state.kind !== "ready" || state.saving) return;

    setState({ ...state, saving: true, saveError: null });

    try {
      const updated = await saveDocument(state.document.id, {
        title: state.title,
        content_json: state.currentJson,
        content_text: state.currentText,
      });
      setState({
        kind: "ready",
        document: updated,
        title: updated.title,
        currentJson: updated.content_json,
        currentText: updated.content_text,
        dirty: false,
        saving: false,
        saveError: null,
      });
    } catch (err) {
      const message = err instanceof Error ? err.message : String(err);
      if (state.kind === "ready") {
        setState({ ...state, saving: false, saveError: message });
      }
    }
  }
    async function handleExport(format: ExportFormat) {
    if (state.kind !== "ready" || exporting !== null) return;
    setExporting(format);
    setExportError(null);
    try {
      await exportAndDownload(state.document.id, format);
    } catch (err) {
      const message = err instanceof Error ? err.message : String(err);
      setExportError(message);
    } finally {
      setExporting(null);
    }
  }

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
          <div
            style={{
              display: "flex",
              alignItems: "baseline",
              justifyContent: "space-between",
              gap: "1rem",
              marginBottom: "0.5rem",
            }}
          >
            <input
              type="text"
              value={state.title}
              onChange={(e) => {
                const newTitle = e.target.value;
                setState({
                  ...state,
                  title: newTitle,
                  dirty: newTitle !== state.document.title || state.dirty,
                });
              }}
              maxLength={255}
              style={{
                fontSize: "1.5rem",
                fontWeight: "bold",
                background: "transparent",
                border: "none",
                color: "var(--color-fg)",
                padding: "0.25rem",
                flex: 1,
                outline: "none",
                borderBottom: "1px solid transparent",
              }}
              onFocus={(e) => {
                e.currentTarget.style.borderBottomColor =
                  "var(--color-border)";
              }}
              onBlur={(e) => {
                e.currentTarget.style.borderBottomColor = "transparent";
              }}
            />
            <button
              onClick={handleSave}
              disabled={!state.dirty || state.saving}
              style={{
                padding: "0.5rem 1.25rem",
                fontSize: "0.95rem",
                borderRadius: 4,
                border: "1px solid var(--color-border)",
                background: state.dirty ? "var(--color-fg)" : "transparent",
                color: state.dirty ? "var(--color-bg)" : "var(--color-fg)",
                cursor:
                  !state.dirty || state.saving ? "not-allowed" : "pointer",
                opacity: !state.dirty ? 0.5 : 1,
              }}
            >
              {state.saving ? "Saving…" : "Save"}
            </button>
          </div>

          <p
            style={{
              color: "var(--color-muted)",
              fontSize: "0.85rem",
              marginTop: 0,
              marginBottom: "1rem",
            }}
          >
            {state.saveError ? (
              <span style={{ color: "var(--color-error)" }}>
                Save failed: {state.saveError}
              </span>
            ) : state.saving ? (
              <>Saving…</>
            ) : state.dirty ? (
              <span style={{ color: "var(--color-warn)" }}>
                Unsaved changes · Ctrl+S to save
              </span>
            ) : (
              <>Saved</>
            )}
          </p>

          <TiptapEditor
            initialContent={JSON.parse(state.document.content_json)}
            onChange={(json, text) => {
              if (state.kind === "ready") {
                const jsonStr = JSON.stringify(json);
                const changed =
                  jsonStr !== state.document.content_json ||
                  text !== state.document.content_text;
                setState({
                  ...state,
                  currentJson: jsonStr,
                  currentText: text,
                  dirty: changed || state.title !== state.document.title,
                });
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
            Edits are saved when you click Save or press Ctrl+S.
          </p>
                    <div
            style={{
              marginTop: "1.5rem",
              padding: "1rem",
              border: "1px solid var(--color-border)",
              borderRadius: 4,
            }}
          >
            <div
              style={{
                display: "flex",
                alignItems: "center",
                gap: "0.75rem",
                flexWrap: "wrap",
              }}
            >
              <span
                style={{
                  fontSize: "0.9rem",
                  color: "var(--color-muted)",
                }}
              >
                Export as:
              </span>
              {(["txt", "docx", "pdf"] as ExportFormat[]).map((fmt) => {
                const isActive = exporting === fmt;
                const disabled =
                  state.dirty ||
                  state.saving ||
                  (exporting !== null && !isActive);
                return (
                  <button
                    key={fmt}
                    onClick={() => handleExport(fmt)}
                    disabled={disabled}
                    style={{
                      padding: "0.4rem 0.9rem",
                      fontSize: "0.85rem",
                      borderRadius: 4,
                      border: "1px solid var(--color-border)",
                      background: isActive
                        ? "var(--color-fg)"
                        : "transparent",
                      color: isActive
                        ? "var(--color-bg)"
                        : "var(--color-fg)",
                      cursor: disabled ? "not-allowed" : "pointer",
                      opacity: disabled ? 0.5 : 1,
                    }}
                  >
                    {isActive
                      ? `Exporting ${fmt.toUpperCase()}…`
                      : fmt.toUpperCase()}
                  </button>
                );
              })}
            </div>
            {state.dirty && (
              <p
                style={{
                  fontSize: "0.8rem",
                  color: "var(--color-warn)",
                  marginTop: "0.5rem",
                  marginBottom: 0,
                }}
              >
                Save your changes before exporting.
              </p>
            )}
            {exportError && (
              <p
                style={{
                  fontSize: "0.85rem",
                  color: "var(--color-error)",
                  marginTop: "0.5rem",
                  marginBottom: 0,
                }}
              >
                Export failed: {exportError}
              </p>
            )}
          </div>
        </>
      )}
    </main>
  );
}