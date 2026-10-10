# AI Transcription & Document Editor

An AI-powered platform for transcribing audio, distinguishing speakers,
editing transcripts and documents, and exporting professional files
(PDF, DOCX, TXT).

> **Status:** Phase 2 — project scaffold. Not yet functional as an application.

## What This Project Will Do

- Upload audio and (later) record from the microphone.
- Transcribe with Whisper.
- Detect and label multiple speakers (diarization with pyannote.audio).
- Edit transcripts and format documents in a rich-text editor.
- Export to PDF, DOCX, and TXT.
- Manage transcription and document history per user.

## What Works Right Now

- `GET /health` returns service + database status.
- Docker Compose brings up backend, frontend, and MySQL.
- A minimal React page fetches `/health` and displays the result.

Nothing else. Authentication, transcription, and editing arrive in later phases.

## Tech Stack

| Layer | Choice |
|---|---|
| Frontend | React 18 + TypeScript + Vite |
| Backend | FastAPI + Pydantic v2 + SQLAlchemy 2.0 |
| Database | MySQL 8.4 (via PyMySQL) |
| Migrations | Alembic |
| ASR | Whisper (via `faster-whisper`) — Phase 4 |
| Diarization | pyannote.audio — Phase 6 |
| Editor | Tiptap — Phase 7 |
| Deployment | Docker Compose |

## Requirements

- Ubuntu 24.04 (native or WSL2)
- Docker Engine 24+ with Compose v2
- Python 3.12
- Node.js 22 + npm 10
- ffmpeg (host convenience; the backend container ships its own)

## Quick Start (Development)

```bash
# 1. Clone and enter
cd /home/muhammad_imran_ab/My_Programs/Full_stack_projects/ai-transcription-document-editor

# 2. Create your environment file
cp .env.example .env
# Edit .env and replace every "replace-me-..." value.

# 3. Bring up the stack
docker compose up --build

# 4. Verify
curl http://localhost:8000/health
# -> {"status":"ok","database":"ok"}
