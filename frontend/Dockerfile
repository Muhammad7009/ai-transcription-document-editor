# syntax=docker/dockerfile:1.7

# ---------- Stage 1: build ----------
FROM node:22-alpine AS builder

WORKDIR /app

# Copy manifests first for layer caching.
COPY package.json package-lock.json* ./

# `npm ci` requires a lockfile; `npm install` works without one.
# We use `npm install` here so the first build (before any lockfile
# exists) succeeds. Once package-lock.json is committed, switch to
# `npm ci` for reproducibility.
RUN npm install

COPY tsconfig.json tsconfig.node.json vite.config.ts index.html ./
COPY src ./src

# `envDir: ".."` in vite.config.ts means Vite looks for `.env` one
# directory up. At build time inside the container that's `/`, which
# doesn't exist. Vite falls back to defaults when the file is
# missing, which is what we want here. The actual API URL for the
# browser is set at *runtime* via build args if needed, or baked
# into the bundle at build time in a later phase.
RUN npm run build

# ---------- Stage 2: serve ----------
FROM nginx:1.27-alpine AS runtime

# Copy built assets
COPY --from=builder /app/dist /usr/share/nginx/html

# Simple SPA fallback: any path serves index.html.
RUN printf 'server {\n\
    listen 80;\n\
    root /usr/share/nginx/html;\n\
    index index.html;\n\
    location / {\n\
        try_files $uri $uri/ /index.html;\n\
    }\n\
}\n' > /etc/nginx/conf.d/default.conf

EXPOSE 80

HEALTHCHECK --interval=30s --timeout=5s --start-period=5s --retries=3 \
    CMD wget -qO- http://localhost/ > /dev/null || exit 1

CMD ["nginx", "-g", "daemon off;"]