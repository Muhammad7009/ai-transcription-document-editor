import { useEffect, useRef, useState } from "react";

import { uploadAudio, type TranscriptionJob } from "../api/transcription";
import { JobStatusPanel } from "../components/JobStatusPanel";

const MAX_RECORDING_SECONDS = 30 * 60; // 30 minutes
const TIMER_INTERVAL_MS = 100;

type RecordState =
  | { kind: "idle" }
  | { kind: "requesting" }
  | { kind: "recording"; elapsedMs: number }
  | { kind: "uploading"; filename: string; loaded: number; total: number }
  | { kind: "processing"; job: TranscriptionJob }
  | { kind: "error"; message: string };

export default function Record() {
  const [state, setState] = useState<RecordState>({ kind: "idle" });
  const [mimeType, setMimeType] = useState<string>("");

  const mediaRecorderRef = useRef<MediaRecorder | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const chunksRef = useRef<BlobPart[]>([]);
  const startTimeRef = useRef<number>(0);
  const timerRef = useRef<number | null>(null);
  const autoStopRef = useRef<number | null>(null);

  // Cleanup on unmount
  useEffect(() => {
    return () => {
      if (timerRef.current !== null) {
        window.clearInterval(timerRef.current);
      }
      if (autoStopRef.current !== null) {
        window.clearTimeout(autoStopRef.current);
      }
      streamRef.current?.getTracks().forEach((t) => t.stop());
    };
  }, []);

  function clearTimers() {
    if (timerRef.current !== null) {
      window.clearInterval(timerRef.current);
      timerRef.current = null;
    }
    if (autoStopRef.current !== null) {
      window.clearTimeout(autoStopRef.current);
      autoStopRef.current = null;
    }
  }

  async function startRecording() {
    setState({ kind: "requesting" });
    chunksRef.current = [];

    if (typeof MediaRecorder === "undefined") {
      setState({
        kind: "error",
        message: "Recording is not supported in this browser.",
      });
      return;
    }

    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: true,
      });
      streamRef.current = stream;

      // Pick the browser's default mimeType (usually webm/opus on
      // Chrome, mp4 on Safari). If we can't read it, leave it
      // unspecified and let the browser decide.
      const recorder = new MediaRecorder(stream);
      mediaRecorderRef.current = recorder;
      setMimeType(recorder.mimeType || "audio/webm");

      recorder.ondataavailable = (event) => {
        if (event.data.size > 0) {
          chunksRef.current.push(event.data);
        }
      };

      recorder.onstop = () => {
        const blob = new Blob(chunksRef.current, {
          type: recorder.mimeType || "audio/webm",
        });
        chunksRef.current = [];
        streamRef.current?.getTracks().forEach((t) => t.stop());
        streamRef.current = null;

        void uploadRecording(blob);
      };

      recorder.onerror = (event) => {
        console.error("MediaRecorder error:", event);
        setState({
          kind: "error",
          message: "Recording failed. Try again.",
        });
      };

      recorder.start();
      startTimeRef.current = Date.now();
      setState({ kind: "recording", elapsedMs: 0 });

      timerRef.current = window.setInterval(() => {
        setState((prev) =>
          prev.kind === "recording"
            ? { ...prev, elapsedMs: Date.now() - startTimeRef.current }
            : prev,
        );
      }, TIMER_INTERVAL_MS);

      autoStopRef.current = window.setTimeout(() => {
        stopRecording();
      }, MAX_RECORDING_SECONDS * 1000);
    } catch (err) {
      const message = describeRecorderError(err);
      setState({ kind: "error", message });
    }
  }

  function stopRecording() {
    clearTimers();
    const recorder = mediaRecorderRef.current;
    if (recorder && recorder.state !== "inactive") {
      recorder.stop();
    }
    mediaRecorderRef.current = null;
  }

  async function uploadRecording(blob: Blob) {
    // Derive a filename from the mimeType: audio/webm -> recording.webm
    const ext = guessExtension(blob.type);
    const filename = `recording-${Date.now()}.${ext}`;
    const file = new File([blob], filename, { type: blob.type });

    setState({
      kind: "uploading",
      filename,
      loaded: 0,
      total: file.size,
    });

    try {
      const job = await uploadAudio(file, (loaded, total) => {
        setState({ kind: "uploading", filename, loaded, total });
      });
      setState({ kind: "processing", job });
    } catch (err) {
      const message = err instanceof Error ? err.message : String(err);
      setState({ kind: "error", message });
    }
  }

  function reset() {
    clearTimers();
    mediaRecorderRef.current = null;
    streamRef.current?.getTracks().forEach((t) => t.stop());
    streamRef.current = null;
    setState({ kind: "idle" });
  }

  return (
    <main>
      <h1>Record audio</h1>
      <p style={{ color: "var(--color-muted)", fontSize: "0.9rem" }}>
        Records via your microphone. Max {MAX_RECORDING_SECONDS / 60} minutes.
        Your browser will ask for permission the first time.
      </p>

      {(state.kind === "idle" || state.kind === "error") && (
        <>
          <button
            onClick={startRecording}
            style={{
              marginTop: "1.5rem",
              padding: "0.75rem 2rem",
              fontSize: "1rem",
            }}
          >
            ● Start recording
          </button>
          {state.kind === "error" && (
            <p className="error" style={{ marginTop: "1rem" }}>
              {state.message}
            </p>
          )}
        </>
      )}

      {state.kind === "requesting" && (
        <p style={{ marginTop: "1.5rem" }}>Requesting microphone access…</p>
      )}

      {state.kind === "recording" && (
        <div style={{ marginTop: "1.5rem" }}>
          <p style={{ fontSize: "2rem", margin: "0 0 0.5rem 0" }}>
            {formatElapsed(state.elapsedMs)}
          </p>
          <p style={{ fontSize: "0.85rem", color: "var(--color-muted)" }}>
            Recording · {mimeType || "unknown format"}
          </p>
          <button
            onClick={stopRecording}
            style={{
              marginTop: "1rem",
              padding: "0.75rem 2rem",
              fontSize: "1rem",
              background: "var(--color-error)",
              color: "white",
            }}
          >
            ■ Stop
          </button>
        </div>
      )}

      {state.kind === "uploading" && (
        <JobStatusPanel
          kind="uploading"
          filename={state.filename}
          loaded={state.loaded}
          total={state.total}
        />
      )}

      {state.kind === "processing" && (
        <JobStatusPanel kind="processing" job={state.job} onReset={reset} />
      )}
    </main>
  );
}

function describeRecorderError(err: unknown): string {
  if (!(err instanceof Error)) return String(err);

  if (err.name === "NotAllowedError") {
    return "Microphone permission denied. Enable it in your browser settings.";
  }
  if (err.name === "NotFoundError") {
    return "No microphone detected. Please connect one and try again.";
  }
  if (err.name === "NotReadableError") {
    return "Microphone is in use by another application.";
  }
  return `Could not start recording: ${err.message}`;
}

function guessExtension(mimeType: string): string {
  if (mimeType.includes("webm")) return "webm";
  if (mimeType.includes("mp4")) return "m4a";
  if (mimeType.includes("ogg")) return "ogg";
  if (mimeType.includes("wav")) return "wav";
  return "bin";
}

function formatElapsed(ms: number): string {
  const totalSec = Math.floor(ms / 1000);
  const minutes = Math.floor(totalSec / 60);
  const seconds = totalSec % 60;
  return `${minutes}:${seconds.toString().padStart(2, "0")}`;
}