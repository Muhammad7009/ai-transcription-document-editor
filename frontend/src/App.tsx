import { useEffect, useState } from "react";

import { getHealth, type HealthResponse } from "./api/client";

type HealthState =
  | { kind: "loading" }
  | { kind: "loaded"; data: HealthResponse }
  | { kind: "error"; message: string };

export default function App() {
  const [health, setHealth] = useState<HealthState>({ kind: "loading" });

  useEffect(() => {
    let cancelled = false;

    getHealth()
      .then((data) => {
        if (!cancelled) setHealth({ kind: "loaded", data });
      })
      .catch((err: unknown) => {
        if (!cancelled) {
          const message = err instanceof Error ? err.message : String(err);
          setHealth({ kind: "error", message });
        }
      });

    return () => {
      cancelled = true;
    };
  }, []);

  return (
    <main>
      <h1>AI Transcription &amp; Document Editor</h1>
      <p>
        Phase 2 scaffold. Backend health is fetched on page load to
        confirm end-to-end connectivity.
      </p>

      <section className="status-card">
        <h2 style={{ fontSize: "1rem", marginTop: 0 }}>Backend status</h2>

        {health.kind === "loading" && (
          <div className="status-row">
            <span className="status-label">Loading…</span>
            <span className="status-value loading">…</span>
          </div>
        )}

        {health.kind === "error" && (
          <div className="status-row">
            <span className="status-label">Error</span>
            <span className="status-value error">{health.message}</span>
          </div>
        )}

        {health.kind === "loaded" && (
          <>
            <div className="status-row">
              <span className="status-label">Service</span>
              <span className="status-value ok">{health.data.status}</span>
            </div>
            <div className="status-row">
              <span className="status-label">Database</span>
              <span
                className={
                  "status-value " +
                  (health.data.database === "ok" ? "ok" : "unavailable")
                }
              >
                {health.data.database}
              </span>
            </div>
            <div className="status-row">
              <span className="status-label">Environment</span>
              <span className="status-value">{health.data.env}</span>
            </div>
          </>
        )}
      </section>

      <p style={{ marginTop: "1.5rem", fontSize: "0.9rem", color: "var(--color-muted)" }}>
        API docs: <a href="http://localhost:8000/docs">http://localhost:8000/docs</a>
      </p>
    </main>
  );
}