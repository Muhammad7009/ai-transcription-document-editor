/**
 * Document API client.
 */

import { get, put ,del,patch} from "./client";

export interface DocumentResponse {
  id: string;
  transcript_id: string;
  title: string;
  content_json: string;
  content_text: string;
  created_at: string;
  updated_at: string;
}

export interface DocumentUpdatePayload {
  title: string;
  content_json: string;
  content_text: string;
}

export function getOrCreateForJob(jobId: string): Promise<DocumentResponse> {
  return get<DocumentResponse>(`/transcriptions/${jobId}/document`);
}

export function getDocument(documentId: string): Promise<DocumentResponse> {
  return get<DocumentResponse>(`/documents/${documentId}`);
}

export function saveDocument(
  documentId: string,
  payload: DocumentUpdatePayload,
): Promise<DocumentResponse> {
  return put<DocumentResponse>(`/documents/${documentId}`, payload);
}


export function renameDocument(
  documentId: string,
  title: string,
): Promise<DocumentResponse> {
  return patch<DocumentResponse>(`/documents/${documentId}`, { title });
}