#!/usr/bin/env bash
set -e
cd "$(dirname "$0")"

# --- Build images if missing ------------------------------------------------
# atde-backend was built manually during the earlier session; the script never
# rebuilt it, so recovery wasn't reproducible. Build only when missing — a
# full rebuild of the 2.4 GB backend image is slow. If you change
# backend/Dockerfile or requirements.txt, run `podman rmi atde-backend` first.
if ! podman image exists atde-backend; then
  podman build -t atde-backend ./backend
fi

# The frontend Dockerfile has two stages: "builder" (Node 22 + deps) and
# "runtime" (nginx). For development we want the builder stage so
# `npm run dev` can serve Vite with HMR. Build only if missing.
if ! podman image exists atde-frontend:dev; then
  podman build -t atde-frontend:dev --target builder ./frontend
fi

# --- Pod ----------------------------------------------------------------
podman pod rm -f atde_pod 2>/dev/null || true
podman pod create --name atde_pod -p 8000:8000 -p 5173:5173

# --- Database ----------------------------------------------------------------
podman run -d --pod atde_pod --name atde_db --env-file ~/atde-db.env \
  -v atde_mysql:/var/lib/mysql docker.io/library/mysql:8.4 \
  --innodb-buffer-pool-size=128M --performance-schema=OFF

echo "waiting for MySQL..."
# `mysqladmin ping` can return 0 while MySQL is still initializing — the
# earlier worker exit(1) was a race against that window. SELECT 1 only
# succeeds once the server is actually accepting queries.
until podman exec atde_db sh -c 'mysql -h 127.0.0.1 -u root -p"$MYSQL_ROOT_PASSWORD" -e "SELECT 1" >/dev/null 2>&1'; do
  sleep 3
done
echo "MySQL ready."

# --- Backend + worker ----------------------------------------------------------------
COMMON="-v $HOME/models:/models:ro --env-file $HOME/atde-pod.env \
  -v $PWD/backend/app:/app/app:ro \
  -v atde_uploads:/app/uploads \
  -v atde_exports:/app/exports \
  -v atde_hf_cache:/app/hf_cache"

podman run -d --pod atde_pod --name atde_backend $COMMON \
  -v $PWD/backend/alembic:/app/alembic:ro \
  -v $PWD/backend/alembic.ini:/app/alembic.ini:ro \
  -v $PWD/backend/tests:/app/tests:ro \
  atde-backend uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
  
podman run -d --pod atde_pod --name atde_worker $COMMON \
  --restart=on-failure:5 \
  atde-backend python -m app.worker

# --- Frontend ----------------------------------------------------------------
# Vite dev server. Deliberately does NOT bind-mount /app/node_modules or the
# whole /app directory — that anonymous-volume mask is what broke the compose
# frontend earlier (vite binary disappears). Only src/ is mounted, :ro, so
# edits on the host trigger HMR in the browser.
podman run -d --pod atde_pod --name atde_frontend \
  --env-file $HOME/atde-pod.env \
  -v $PWD/frontend/src:/app/src:ro \
  atde-frontend:dev npm run dev