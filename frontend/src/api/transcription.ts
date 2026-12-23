/**
 * Transcription API client.
 */

import { get, postFormData ,del,patch} from "./client";

export type JobStatus = "queued" | "transcribing" | "completed" | "failed";

export interface TranscriptionJob {
  id: string;
  status: JobStatus;
  source_type: "upload" | "recording";
  original_filename: string;
  duration_seconds: number | null;
  language: string | null;
  error_message: string | null;
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
  document_id: string | null;       // ← new
  document_title: string | null;    // ← new
}

export function uploadAudio(
  file: File,
  onProgress?: (loaded: number, total: number) => void,
): Promise<TranscriptionJob> {
  const form = new FormData();
  form.append("file", file, file.name);
  return postFormData<TranscriptionJob>(
    "/transcriptions/upload",
    form,
    onProgress,
  );
}

export function getJob(jobId: string): Promise<TranscriptionJob> {
  return get<TranscriptionJob>(`/transcriptions/${jobId}`);
}
export interface TranscriptSegment {
  segment_index: number;
  start_ms: number;
  end_ms: number;
  text: string;
  speaker_label: string | null;
  confidence: number | null;
}

export interface TranscriptResponse {
  transcript_id: string;
  job_id: string;
  language: string;
  full_text: string;
  segments: TranscriptSegment[];
}

export function listJobs(): Promise<TranscriptionJob[]> {
  return get<TranscriptionJob[]>("/transcriptions");
}

export function getTranscript(jobId: string): Promise<TranscriptResponse> {
  return get<TranscriptResponse>(`/transcriptions/${jobId}/transcript`);
}
export function deleteJob(jobId: string): Promise<void> {
  return del(`/transcriptions/${jobId}`);
}