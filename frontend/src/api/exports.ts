/**
 * Export API — thin wrapper over /documents/{id}/export(s).
 */

import { getBlob, post } from "./client";

export type ExportFormat = "txt" | "docx" | "pdf";

export interface ExportRecord {
  id: string;
  document_id: string;
  format: ExportFormat | string;
  file_size_bytes: number;
  original_title: string;
  created_at: string;
  download_url: string;
}

/** POST /documents/{id}/export — creates a new export and returns its metadata. */
export function createExport(
  documentId: string,
  format: ExportFormat,
): Promise<ExportRecord> {
  return post<ExportRecord>(`/documents/${documentId}/export`, { format });
}

export interface DownloadedExport {
  blob: Blob;
  filename: string;
}

/**
 * Fetch the bytes behind an export record's download_url.
 * Uses getBlob() so the Authorization header is attached — the raw
 * download_url alone won't work in a plain anchor tag because the
 * backend requires the Bearer token.
 */
export async function downloadExport(
  record: ExportRecord,
): Promise<DownloadedExport> {
  const { blob, filename } = await getBlob(record.download_url);
  const fallback = `${record.original_title || "document"}.${record.format}`;
  return { blob, filename: filename ?? fallback };
}

/** Trigger the browser to save a Blob under a chosen filename. */
export function saveBlobToDisk(blob: Blob, filename: string): void {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  URL.revokeObjectURL(url);
}

/** Convenience: create the export, fetch the bytes, trigger download. */
export async function exportAndDownload(
  documentId: string,
  format: ExportFormat,
): Promise<void> {
  const record = await createExport(documentId, format);
  const { blob, filename } = await downloadExport(record);
  saveBlobToDisk(blob, filename);
}