/**
 * Rich text editor built on Tiptap (ProseMirror).
 *
 * Exposes a controlled component: parent provides initial content
 * (Tiptap JSON), editor reports changes via `onChange`. The parent
 * decides what to do with the JSON (save, discard, etc.).
 *
 * This batch is UI-only. The parent will wire it to real data in
 * later batches.
 */

import { EditorContent, useEditor } from "@tiptap/react";
import StarterKit from "@tiptap/starter-kit";
import Underline from "@tiptap/extension-underline";
import TextAlign from "@tiptap/extension-text-align";
import Link from "@tiptap/extension-link";
import Placeholder from "@tiptap/extension-placeholder";

import EditorToolbar from "./EditorToolbar";

interface Props {
  /** Initial Tiptap JSON. Defaults to an empty doc if omitted. */
  initialContent?: Record<string, unknown> | null;
  /** Called whenever the document changes. */
  onChange?: (json: Record<string, unknown>, text: string) => void;
  /** Read-only mode (no editing). */
  editable?: boolean;
}

const DEFAULT_CONTENT = {
  type: "doc",
  content: [
    {
      type: "paragraph",
      content: [
        {
          type: "text",
          text: "Start typing here, or use the toolbar to format.",
        },
      ],
    },
  ],
};

export default function TiptapEditor({
  initialContent,
  onChange,
  editable = true,
}: Props) {
  const editor = useEditor({
    extensions: [
      StarterKit.configure({
        heading: { levels: [1, 2, 3] },
      }),
      Underline,
      TextAlign.configure({
        types: ["heading", "paragraph"],
      }),
      Link.configure({
        openOnClick: false,
        autolink: true,
        HTMLAttributes: { rel: "noopener noreferrer nofollow" },
      }),
      Placeholder.configure({
        placeholder: "Start typing…",
      }),
    ],
    content: initialContent ?? DEFAULT_CONTENT,
    editable,
    onUpdate: ({ editor }) => {
      if (onChange) {
        onChange(editor.getJSON(), editor.getText());
      }
    },
  });

  if (!editor) {
    return <p>Loading editor…</p>;
  }

  return (
    <div
      style={{
        border: "1px solid var(--color-border)",
        borderRadius: 8,
        overflow: "hidden",
        backgroundColor: "var(--color-bg)",
      }}
    >
      {editable && <EditorToolbar editor={editor} />}
      <EditorContent
        editor={editor}
        style={{
          padding: "1rem",
          minHeight: 300,
        }}
      />
    </div>
  );
}