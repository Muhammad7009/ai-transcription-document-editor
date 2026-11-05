"""
Document export service.

Generates a file from a Document in a requested format, stores it
on disk under EXPORT_DIR/{user_id}/, and records metadata in the
exported_files table.

Supported formats:
  - txt   (Batch 8A)
  - docx  (Batch 8B)
  - pdf   (Batch 8C, pending)
"""

import io
import json
import logging
import os
import uuid
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import Document, ExportedFile, User


log = logging.getLogger(__name__)


class ExportError(Exception):
    """Base class for export errors."""


class UnsupportedFormat(ExportError):
    """The requested format is not implemented."""


SUPPORTED_FORMATS = {"txt", "docx"}


def export_document(
    db: Session,
    user: User,
    document: Document,
    fmt: str,
) -> ExportedFile:
    """Generate an export, save to disk, return metadata."""
    fmt = fmt.lower().strip()
    if fmt not in SUPPORTED_FORMATS:
        raise UnsupportedFormat(
            f"format '{fmt}' not yet supported; "
            f"available: {sorted(SUPPORTED_FORMATS)}"
        )

    settings = get_settings()

    # Generate content
    if fmt == "txt":
        content_bytes = _generate_txt(document)
    elif fmt == "docx":
        content_bytes = _generate_docx(document)
    else:
        raise UnsupportedFormat(f"no generator for '{fmt}'")

    # Compute path
    export_id = uuid.uuid4()
    user_dir = Path(settings.export_dir) / str(user.id)
    user_dir.mkdir(parents=True, exist_ok=True)
    filename = f"{export_id}.{fmt}"
    full_path = user_dir / filename

    # Write
    try:
        full_path.write_bytes(content_bytes)
        os.chmod(full_path, 0o600)
    except OSError as exc:
        raise ExportError(f"failed to write export file: {exc}") from exc

    # Persist metadata
    relative_path = str(full_path.relative_to(settings.export_dir))
    record = ExportedFile(
        id=export_id,
        document_id=document.id,
        user_id=user.id,
        format=fmt,
        file_path=relative_path,
        file_size_bytes=len(content_bytes),
        original_title=document.title[:255],
    )
    db.add(record)
    db.commit()
    db.refresh(record)

    log.info(
        "exported document %s as %s (%d bytes) -> %s",
        document.id,
        fmt,
        len(content_bytes),
        relative_path,
    )
    return record


def get_export_file_for_user(
    db: Session,
    user: User,
    export_id: uuid.UUID,
) -> ExportedFile | None:
    """Return the ExportedFile if it exists and belongs to the user."""
    return db.execute(
        select(ExportedFile).where(
            ExportedFile.id == export_id,
            ExportedFile.user_id == user.id,
        )
    ).scalar_one_or_none()


def get_absolute_path(export: ExportedFile) -> Path:
    """Return the absolute filesystem path of the export file."""
    settings = get_settings()
    return Path(settings.export_dir) / export.file_path


# ----------------------------------------------------------------------
# Format generators
# ----------------------------------------------------------------------

def _generate_txt(document: Document) -> bytes:
    """TXT export: title + blank line + content_text."""
    title = document.title.strip() or "Untitled"
    body = document.content_text.strip()

    if body:
        text = f"{title}\n{'=' * len(title)}\n\n{body}\n"
    else:
        text = f"{title}\n{'=' * len(title)}\n\n(empty document)\n"

    return text.encode("utf-8")


def _generate_docx(document: Document) -> bytes:
    """DOCX export: walk Tiptap JSON tree, emit Word document."""
    from docx import Document as DocxDocument
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.shared import Pt

    docx = DocxDocument()

    # Title
    docx.add_heading(document.title or "Untitled", level=0)

    # Parse Tiptap JSON
    try:
        content = json.loads(document.content_json)
    except json.JSONDecodeError as exc:
        raise ExportError(f"document JSON is malformed: {exc}") from exc

    nodes = content.get("content", [])
    if not nodes:
        docx.add_paragraph("(empty document)")
        buf = io.BytesIO()
        docx.save(buf)
        return buf.getvalue()

    for node in nodes:
        _add_node_to_docx(docx, node, WD_ALIGN_PARAGRAPH)

    buf = io.BytesIO()
    docx.save(buf)
    return buf.getvalue()


def _add_node_to_docx(docx, node: dict, WD_ALIGN_PARAGRAPH) -> None:
    """Recursively add a Tiptap node to the DOCX document."""
    node_type = node.get("type")
    attrs = node.get("attrs", {}) or {}
    content = node.get("content", []) or []

    # Alignment mapping
    align_map = {
        "left": WD_ALIGN_PARAGRAPH.LEFT,
        "center": WD_ALIGN_PARAGRAPH.CENTER,
        "right": WD_ALIGN_PARAGRAPH.RIGHT,
        "justify": WD_ALIGN_PARAGRAPH.JUSTIFY,
    }
    alignment = align_map.get(attrs.get("textAlign"))

    if node_type == "paragraph":
        para = docx.add_paragraph()
        if alignment is not None:
            para.alignment = alignment
        for child in content:
            _add_inline_to_para(para, child)
        return

    if node_type == "heading":
        level = attrs.get("level", 1)
        para = docx.add_heading(level=level)
        for child in content:
            _add_inline_to_para(para, child)
        return

    if node_type == "bulletList":
        for item in content:
            _add_list_item(docx, item, bullet=True)
        return

    if node_type == "orderedList":
        for item in content:
            _add_list_item(docx, item, bullet=False)
        return

    if node_type == "blockquote":
        # Emit each child paragraph with 'Quote' style
        for child in content:
            if child.get("type") == "paragraph":
                para = docx.add_paragraph(style="Quote")
                for inline in child.get("content", []) or []:
                    _add_inline_to_para(para, inline)
        return

    if node_type == "codeBlock":
        text = "".join(
            c.get("text", "") for c in content if c.get("type") == "text"
        )
        para = docx.add_paragraph()
        run = para.add_run(text)
        run.font.name = "Courier New"
        run.font.size = Pt(10)
        return

    # Unknown block type: dump text
    para = docx.add_paragraph()
    for child in content:
        _add_inline_to_para(para, child)


def _add_inline_to_para(para, node: dict) -> None:
    """Add an inline node (text with marks) to a paragraph."""
    node_type = node.get("type")
    if node_type != "text":
        return  # ignore inline non-text

    text = node.get("text", "")
    if not text:
        return

    marks = node.get("marks", []) or []
    mark_types = {m.get("type") for m in marks}

    run = para.add_run(text)
    if "bold" in mark_types:
        run.bold = True
    if "italic" in mark_types:
        run.italic = True
    if "underline" in mark_types:
        run.underline = True
    if "code" in mark_types:
        run.font.name = "Courier New"
    # Links: python-docx doesn't support inline hyperlinks without XML
    # manipulation. We emit the text plus URL annotation as plain text.
    if "link" in mark_types:
        for m in marks:
            if m.get("type") == "link":
                href = (m.get("attrs") or {}).get("href", "")
                if href:
                    annotation = para.add_run(f" ({href})")
                    annotation.font.size = Pt(9)
                    annotation.font.color.rgb = None  # inherit
                break


def _add_list_item(docx, item: dict, bullet: bool) -> None:
    """Add a list item (typically a listItem node wrapping a paragraph)."""
    style = "List Bullet" if bullet else "List Number"
    # A listItem usually contains one paragraph
    for child in item.get("content", []) or []:
        if child.get("type") == "paragraph":
            para = docx.add_paragraph(style=style)
            for inline in child.get("content", []) or []:
                _add_inline_to_para(para, inline)
        else:
            _add_node_to_docx(docx, child, None)  # fallback