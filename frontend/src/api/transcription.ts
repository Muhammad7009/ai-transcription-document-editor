/**
 * Transcription API client.
 */

import { get, postFormData } from "./client";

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