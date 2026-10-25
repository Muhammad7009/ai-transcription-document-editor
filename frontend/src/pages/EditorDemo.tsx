/**
 * TEMPORARY: Editor demo page for testing the Tiptap UI in isolation.
 * Will be removed in Batch 7C when the real /documents/:id route ships.
 */

import { useState } from "react";

import TiptapEditor from "../components/editor/TiptapEditor";

export default function EditorDemo() {
  const [lastSave, setLastSave] = useState<string>("");

  return (
    <main>
      <h1>Editor demo</h1>
      <p style={{ color: "var(--color-muted)", fontSize: "0.9rem" }}>
        Temporary page for testing the Tiptap editor. Will be replaced in
        Batch 7C.
      </p>

      <div style={{ marginTop: "1.5rem" }}>
        <TiptapEditor
          onChange={(json, text) => {
            const preview = text.slice(0, 60).replace(/\n/g, " ");
            setLastSave(
              `${text.length} chars · JSON ${JSON.stringify(json).length} bytes · "${preview}${text.length > 60 ? "…" : ""}"`,
            );
          }}
        />
      </div>

      <p
        style={{
          marginTop: "1rem",
          fontSize: "0.85rem",
          color: "var(--color-muted)",
        }}
      >
        Latest change: {lastSave || "(none yet)"}
      </p>
    </main>
  );
}