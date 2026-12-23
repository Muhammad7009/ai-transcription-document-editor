# Phase 10 — QA Verification Report

- **Date:** 2026-12-23
- **Environment:** Ubuntu 24.04 WSL2 · Podman pod `atde_pod` · MySQL 8.4.13
- **Backend suite:** 147 passed, 1 skipped (diarization, disabled by config)
- **Frontend:** Vite 6.4.6, HTTP 200 on :5173
- **Verified by:** manual browser walkthrough with fresh-user DB

## End-to-end verification — 10/10 passed

| # | Step | Result |
|---|------|--------|
| 1 | Register new account | ✅ |
| 2 | Upload audio → transcribe → job `completed` | ✅ |
| 3 | View transcript with segments + timestamps | ✅ |
| 4 | Open editor — Tiptap loads, formatting works | ✅ |
| 5 | Edit + Save + reload — edits persisted | ✅ |
| 6 | Export TXT / DOCX / PDF — files download and render | ✅ |
| 7 | History shows document title + rename button | ✅ |
| 8 | Rename inline — title updates and persists | ✅ |
| 9 | Search filters list, "X of Y" shown, Clear resets | ✅ |
| 10 | Delete with confirm dialog — job gone, refresh confirms | ✅ |

## Test suite summary

| Suite | Tests | Status |
|---|---|---|
| test_audio_service.py | 5 | ✅ |
| test_auth_api.py | 14 | ✅ |
| test_auth_service.py | 10 | ✅ |
| test_diarization_service.py | 3 (1 skipped) | ✅ |
| test_document_model.py | 6 | ✅ |
| test_documents_api.py | 19 | ✅ |
| test_documents_edge_cases.py | 4 | ✅ |
| test_exports_api.py | 13 | ✅ |
| test_health.py | 3 | ✅ |
| test_jwt.py | 7 | ✅ |
| test_security.py | 4 | ✅ |
| test_transcription_api.py | 23 | ✅ |
| test_transcription_models.py | 13 | ✅ |
| test_transcription_service.py | 3 | ✅ |
| test_whisper_load.py | 5 | ✅ |
| test_worker.py | 16 | ✅ |
| **Total** | **148** | **147 passed, 1 skipped** |

## Known limitations

- **Diarization disabled** by config (`DIARIZATION_ENABLED=false`). `pyannote.audio 3.1` is installed; test skipped.
- **No real-time transcription** — upload-only MVP. Streaming / recording is Phase 5 (deferred).
- **No pagination** in History — client-side filter, fine up to ~hundreds of jobs.
- **No collaborative editing** — single-user per document; last-writer-wins.
- **No auto-save** — explicit Save only (button or Ctrl+S).
- **Search is client-side** — no `?q=` backend param; documented deferral.
- **Backend `--reload` not enabled** — uvicorn needs `podman restart atde_backend` after code change.
- **MySQL REPEATABLE READ** — test verification needs `db_session.rollback()` after API commit to see fresh snapshot (handled in the delete tests).

## Deferred backlog

- `docs/architecture.md` deployment topology rewrite (still claims WSL2/Docker Compose).
- `--reload` on backend uvicorn (dev convenience).
- Phase 12 deployment target (decision pending — local-only, VPS, or defer).
- Search/filter: move to server-side if job count exceeds a few hundred.
- Re-sync document from transcript (Phase 9+ per architecture.md).

## Recovery notes (from prior session)

- Frontend not alive → missing launch path under Podman; added to `run-atde.sh`.
- Worker exit(1) on DB race → `mysqladmin ping` returned during init; replaced with `SELECT 1`.
- Worker exit(1) mid-persist → no try/except around `_persist_result`; fixed with boot sweep (`_recover_stale_jobs`) and error handling.
- Recurring test drift → `Ctrl+C` skipped `clean_db` teardown; fixed with `pytest_sessionfinish` hook.