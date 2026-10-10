# syntax=docker/dockerfile:1.7

FROM python:3.12-slim-bookworm

# System dependencies.
# - ffmpeg: audio decoding/encoding, required by Whisper (Phase 4).
# - curl: used by Docker healthcheck in Batch 2D.
# - build-essential: needed only if a wheel isn't available for some
#   dependency. Remove if all deps install from wheels cleanly.
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        ffmpeg \
        curl \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Install Python deps first, so Docker caches this layer when only
# application code changes.
COPY requirements.txt .
RUN pip install --no-cache-dir --upgrade pip \
    && pip install --no-cache-dir -r requirements.txt

# Copy application code.
COPY app ./app
COPY pytest.ini .

# Runtime user: never run as root in a container.
RUN useradd --create-home --uid 1000 appuser \
    && chown -R appuser:appuser /app
USER appuser

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD curl -f http://localhost:8000/health || exit 1

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]