# Architecture

> This document records architectural decisions as the project evolves.
> It is descriptive, not aspirational. If something is listed here, it
> is either already implemented or explicitly planned with a phase number.

## Guiding Principles

- **Modular monolith.** Frontend, backend, database, and ML live in one
  deployable system. Services split only when a demonstrated need appears.
- **KISS / YAGNI.** No abstraction without a current consumer.
- **Separation of concerns.** API routing, business logic, persistence,
  and ML inference are distinct layers.
- **Correctness before cleverness.** A working, maintainable design beats
  a fast, fragile one.

## Layered Structure (Backend)

```
api/        HTTP concerns only — routes, request parsing, status codes.
            No SQL. No ML. No filesystem.
services/   Business rules — ownership checks, workflow orchestration.
            Testable without HTTP or a running server.
models/     SQLAlchemy ORM — persistence only.
schemas/    Pydantic DTOs — API contracts. Never expose ORM objects.
db/         Engine, session factory, declarative base.
core/       Configuration and cross-cutting concerns.
workers/    (Phase 4+) Long-running job execution. Added when the
            Whisper pipeline exists and cannot run inside request handlers.
```

**Why this split:** Each layer has an independently testable purpose.
The API layer can be replaced with a CLI without touching services.
Services can be tested without spinning up HTTP. ML code can be
swapped (e.g. Whisper → faster-whisper) without touching routes.

## Data Model (Planned)

Seven entities, introduced across phases. **None exist yet** — Phase 3
creates the first migration.

| Entity | Introduced | Purpose |
|---|---|---|
| `User` | Phase 3 | Account and ownership root |
| `RefreshToken` | Phase 3 | Server-side revocation list for JWTs |
| `TranscriptionJob` | Phase 4 | One audio-processing attempt (status, source file, errors) |
| `Transcript` | Phase 4 | Recognized text + language for a completed job |
| `TranscriptSegment` | Phase 4/6 | Timestamped, speaker-labeled text spans |
| `Document` | Phase 7 | Editable Tiptap JSON + denormalized plain text |
| `ExportedFile` | Phase 8 | Generated PDF/DOCX/TXT artifacts |

Relationships and constraints are defined in Phase 3 and refined as
each entity is introduced.

## Two-Layer Transcript / Document Model

Transcripts and documents are **not the same thing.**

- A **transcript** is produced by the ASR pipeline. It is segmented,
  timestamped, and (in Phase 6) speaker-labeled. It is a *record of
  what was said.*
- A **document** is what the user edits. It is a Tiptap JSON tree with
  free-form formatting. It is a *record of what the user wants to
  present.*

The document is **projected from** the transcript once, at first open
in the editor. After that, the document is authoritative and the
transcript segments are frozen for reference. A future "re-sync from
transcript" action (Phase 9+) can regenerate the document, with an
explicit warning about lost formatting.

This avoids a bidirectional-sync problem that would otherwise dominate
the entire editor phase.

## Audio Pipeline (Planned — Phase 4)

```
Upload → validate size → save to temp → ffprobe → reject or accept
       → normalize to 16 kHz mono WAV (ffmpeg)
       → store normalized file
       → enqueue TranscriptionJob
       → worker: Whisper transcribe
       → worker: pyannote diarize (Phase 6)
       → persist Transcript + TranscriptSegment rows
```

**Why normalize to 16 kHz mono WAV:**
- Whisper internally resamples to this format anyway.
- pyannote also expects it.
- One conversion, one format, one failure mode to debug.

**Why a worker, not inline transcription:**
- Whisper on CPU runs at roughly real-time factor 1–3×.
- A 30-minute upload would block a request handler for up to 90 minutes.
- The API must stay responsive regardless of audio length.
- This is not optional once real uploads exist.

## Deployment Topology (Development)

Docker Compose services, all running inside WSL2:

```
frontend  (Vite dev server, port 5173)
backend   (uvicorn, port 8000)
db        (MySQL 8.4, port 3306)
worker    (Phase 4 — same image as backend, different entrypoint)
```

Named volumes: `mysql_data`, `uploads_data`, `exports_data`,
`hf_cache` (Phase 6, for pyannote model weights).

**Browser reaching backend:** the browser runs on Windows; the backend
runs in WSL2. WSL2 forwards `localhost` by default, so
`http://localhost:8000` from the Windows browser reaches the backend
container. The frontend must therefore use
`VITE_API_BASE_URL=http://localhost:8000`, **not** the Docker service
name `backend`.

## Known Constraints

- **Whisper is not a streaming model.** MVP supports upload-only
  transcription. Real-time behavior (Phase 5) will be chunked
  pseudo-streaming with documented latency limits — not genuine
  incremental decoding.
- **Diarization labels are cluster IDs, not identities.** The system
  infers *which segments likely belong to the same speaker.* It does
  not identify who that speaker is.
- **No GPU assumed.** Model choices default to CPU-compatible variants
  (`faster-whisper` with `int8` compute). GPU acceleration is a
  deployment-time option, not an architectural assumption.

## Decision Log

Decisions are recorded as they're made. Format: date, decision, reason,
revisit conditions.

| Date | Decision | Reason | Revisit if |
|---|---|---|---|
| — | Modular monolith over microservices | Single developer; no scale pressure | Team grows or ML needs independent scaling |
| — | `faster-whisper` over `openai-whisper` | ~4× faster, lower RAM, same weights | Never |
| — | Worker process for ML, not inline async | ML blocks event loop regardless of `async def` | Never for long audio |
| — | Two-layer transcript/document model | Avoids bidirectional sync | If real-time doc+transcript co-editing is required |
| — | Normalize audio to 16 kHz mono WAV | Single format for ASR + diarization | Never |
| — | No separate `Speaker` table | Labels are free text; YAGNI | If cross-document speaker identity is needed |

## Deployment Status

Undecided. Phase 12 will evaluate hosting targets. The application is
designed for a single VM with persistent disk storage. Serverless
platforms are not targeted because Whisper and pyannote exceed typical
free-tier memory and CPU-time limits.
## Deployment Topology (Development)

Docker Compose services, all running inside WSL2:

| Service | Image | Port | Purpose |
|---|---|---|---|
| `db` | `mysql:8.4` | 3306 (host) | Persistent data store |
| `backend` | built from `backend/Dockerfile` | 8000 (host) | FastAPI app, live reload |
| `frontend` | built from `frontend/Dockerfile`, `target: builder` | 5173 (host) | Vite dev server, HMR |

Named volumes: `mysql_data`, `uploads_data`, `exports_data`.
A `worker` service (Phase 4) will reuse the backend image with a
different entrypoint. A `hf_cache` volume will be added in Phase 6
for pyannote model weights.

**Browser reaching backend:** the browser runs on Windows; the
backend runs in WSL2 and is exposed on `localhost:8000`. WSL2
forwards `localhost` by default. The frontend therefore uses
`VITE_API_BASE_URL=http://localhost:8000`, **not** the Docker
service name `backend` — the browser cannot resolve Docker-internal
hostnames.

**Backend reaching DB:** the backend container uses the compose
service name `db` as hostname, via `DATABASE_URL` in `.env`. The
`depends_on: condition: service_healthy` guard ensures the backend
starts only after MySQL accepts connections.

**Hot reload:** backend code is bind-mounted (`./backend/app:/app/app`),
frontend source is bind-mounted (`./frontend:/app`) with an anonymous
volume protecting container-side `node_modules`.