/**
 * Formatting toolbar for Tiptap editor.
 *
 * Buttons toggle inline marks (bold, italic, underline), block styles
 * (headings, lists, blockquote, code), alignment, and links.
 */

import type { Editor } from "@tiptap/react";

interface Props {
  editor: Editor;
}

export default function EditorToolbar({ editor }: Props) {
  return (
    <div
      style={{
        display: "flex",
        flexWrap: "wrap",
        gap: "0.25rem",
        padding: "0.5rem",
        borderBottom: "1px solid var(--color-border)",
        backgroundColor: "rgba(127, 127, 127, 0.05)",
      }}
    >
      <ToolbarButton
        editor={editor}
        label="B"
        title="Bold (Ctrl+B)"
        isActive={editor.isActive("bold")}
        onClick={() => editor.chain().focus().toggleBold().run()}
        bold
      />
      <ToolbarButton
        editor={editor}
        label="I"
        title="Italic (Ctrl+I)"
        isActive={editor.isActive("italic")}
        onClick={() => editor.chain().focus().toggleItalic().run()}
        italic
      />
      <ToolbarButton
        editor={editor}
        label="U"
        title="Underline (Ctrl+U)"
        isActive={editor.isActive("underline")}
        onClick={() => editor.chain().focus().toggleUnderline().run()}
        underline
      />

      <Divider />

      <ToolbarButton
        editor={editor}
        label="H1"
        title="Heading 1"
        isActive={editor.isActive("heading", { level: 1 })}
        onClick={() =>
          editor.chain().focus().toggleHeading({ level: 1 }).run()
        }
      />
      <ToolbarButton
        editor={editor}
        label="H2"
        title="Heading 2"
        isActive={editor.isActive("heading", { level: 2 })}
        onClick={() =>
          editor.chain().focus().toggleHeading({ level: 2 }).run()
        }
      />
      <ToolbarButton
        editor={editor}
        label="H3"
        title="Heading 3"
        isActive={editor.isActive("heading", { level: 3 })}
        onClick={() =>
          editor.chain().focus().toggleHeading({ level: 3 }).run()
        }
      />

      <Divider />

      <ToolbarButton
        editor={editor}
        label="•"
        title="Bullet list"
        isActive={editor.isActive("bulletList")}
        onClick={() => editor.chain().focus().toggleBulletList().run()}
      />
      <ToolbarButton
        editor={editor}
        label="1."
        title="Numbered list"
        isActive={editor.isActive("orderedList")}
        onClick={() => editor.chain().focus().toggleOrderedList().run()}
      />
      <ToolbarButton
        editor={editor}
        label="❝"
        title="Blockquote"
        isActive={editor.isActive("blockquote")}
        onClick={() => editor.chain().focus().toggleBlockquote().run()}
      />
      <ToolbarButton
        editor={editor}
        label="&lt;/&gt;"
        title="Code"
        isActive={editor.isActive("code")}
        onClick={() => editor.chain().focus().toggleCode().run()}
      />

      <Divider />

      <ToolbarButton
        editor={editor}
        label="←"
        title="Align left"
        isActive={editor.isActive({ textAlign: "left" })}
        onClick={() => editor.chain().focus().setTextAlign("left").run()}
      />
      <ToolbarButton
        editor={editor}
        label="↔"
        title="Align center"
        isActive={editor.isActive({ textAlign: "center" })}
        onClick={() => editor.chain().focus().setTextAlign("center").run()}
      />
      <ToolbarButton
        editor={editor}
        label="→"
        title="Align right"
        isActive={editor.isActive({ textAlign: "right" })}
        onClick={() => editor.chain().focus().setTextAlign("right").run()}
      />

      <Divider />

      <ToolbarButton
        editor={editor}
        label="🔗"
        title="Insert / edit link"
        isActive={editor.isActive("link")}
        onClick={() => {
          const previousUrl = editor.getAttributes("link").href;
          const url = window.prompt("Link URL:", previousUrl ?? "https://");
          if (url === null) return; // cancelled
          if (url === "") {
            editor.chain().focus().extendMarkRange("link").unsetLink().run();
            return;
          }
          editor
            .chain()
            .focus()
            .extendMarkRange("link")
            .setLink({ href: url })
            .run();
        }}
      />

      <Divider />

      <ToolbarButton
        editor={editor}
        label="↶"
        title="Undo (Ctrl+Z)"
        isActive={false}
        disabled={!editor.can().undo()}
        onClick={() => editor.chain().focus().undo().run()}
      />
      <ToolbarButton
        editor={editor}
        label="↷"
        title="Redo (Ctrl+Shift+Z)"
        isActive={false}
        disabled={!editor.can().redo()}
        onClick={() => editor.chain().focus().redo().run()}
      />
    </div>
  );
}

interface ButtonProps {
  editor: Editor; // eslint-disable-line @typescript-eslint/no-unused-vars
  label: string;
  title: string;
  isActive: boolean;
  onClick: () => void;
  disabled?: boolean;
  bold?: boolean;
  italic?: boolean;
  underline?: boolean;
}

function ToolbarButton({
  label,
  title,
  isActive,
  onClick,
  disabled,
  bold,
  italic,
  underline,
}: ButtonProps) {
  return (
    <button
      type="button"
      title={title}
      onClick={onClick}
      disabled={disabled}
      style={{
        padding: "0.25rem 0.5rem",
        minWidth: 28,
        borderRadius: 4,
        border: "1px solid transparent",
        background: isActive ? "var(--color-fg)" : "transparent",
        color: isActive ? "var(--color-bg)" : "var(--color-fg)",
        cursor: disabled ? "not-allowed" : "pointer",
        opacity: disabled ? 0.4 : 1,
        fontSize: "0.9rem",
        fontWeight: bold ? 700 : 400,
        fontStyle: italic ? "italic" : "normal",
        textDecoration: underline ? "underline" : "none",
      }}
    >
      {label}
    </button>
  );
}

function Divider() {
  return (
    <span
      style={{
        width: 1,
        margin: "0 0.25rem",
        backgroundColor: "var(--color-border)",
        alignSelf: "stretch",
      }}
    />
  );
}