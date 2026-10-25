/**
 * Document API client.
 */

import { get } from "./client";

export interface DocumentResponse {
  id: string;
  transcript_id: string;
  title: string;
  content_json: string;
  content_text: string;
  created_at: string;
  updated_at: string;
}

export function getOrCreateForJob(jobId: string): Promise<DocumentResponse> {
  return get<DocumentResponse>(`/transcriptions/${jobId}/document`);
}

export function getDocument(documentId: string): Promise<DocumentResponse> {
  return get<DocumentResponse>(`/documents/${documentId}`);
}