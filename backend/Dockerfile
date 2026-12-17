FROM python:3.12-slim-bookworm

# System dependencies.
# - ffmpeg: audio decoding/encoding, required by Whisper.
# - curl: used by Docker healthcheck.
FROM python:3.12-slim-bookworm

# System dependencies.
# - ffmpeg: audio decoding/encoding, required by Whisper.
# - curl: used by Docker healthcheck.
# - libpango*, libcairo2, libgdk-pixbuf, libffi: WeasyPrint (Phase 8C).
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        ffmpeg \
        curl \
        libpango-1.0-0 \
        libpangoft2-1.0-0 \
        libcairo2 \
        libgdk-pixbuf-2.0-0 \
        libffi-dev \
    && rm -rf /var/lib/apt/lists/*

# Prefer IPv4 over IPv6 for all name resolution inside the container.
# Some WSL2 hosts have broken IPv6 routing; without this, Python's
# requests stack can hang trying IPv6 first before falling back.
RUN echo 'precedence ::ffff:0:0/96  100' >> /etc/gai.conf

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir --upgrade pip \
    && pip install --no-cache-dir \
        --retries 10 \
        --timeout 120 \
        --extra-index-url https://download.pytorch.org/whl/cpu \
        -r requirements.txt

COPY app ./app
COPY pytest.ini .

# Non-root user. Also pre-create the HF cache directory so the
# hf_cache volume mount has a writable home.
RUN useradd --create-home --uid 1000 appuser \
    && mkdir -p /app/hf_cache /app/uploads /app/exports \
    && chown -R appuser:appuser /app
USER appuser

# Ensure the HF toolchain writes into the app-owned directory, and
# that Python networking prefers IPv4 (belt-and-suspenders with gai.conf).
ENV HF_HOME=/app/hf_cache

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD curl -f http://localhost:8000/health || exit 1

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]