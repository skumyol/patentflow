# Stage 1: Build the frontend SPA.
# Node 24 (matches frontend/package.json engines >=24), pnpm from corepack.
FROM node:24-alpine AS frontend-build
WORKDIR /build
RUN corepack enable && corepack prepare pnpm@11.18.0 --activate
COPY frontend/package.json frontend/pnpm-lock.yaml ./
RUN pnpm install --frozen-lockfile
COPY frontend/ ./
RUN pnpm build

# Stage 2: Backend runtime — Python 3.13 (matches pyproject.toml >=3.13),
# uv for dependency management (per CLAUDE.md: uv for Python, never pip).
FROM python:3.13-slim AS backend
WORKDIR /app

# Install uv via the official standalone installer.
# Not using the ghcr.io image because some registries deny pulls from ghcr.
RUN pip install --no-cache-dir uv

# Install deps before copying code so this layer is cached across rebuilds.
COPY backend/pyproject.toml backend/uv.lock ./
RUN uv sync --frozen --no-dev

# Copy the backend source.
COPY backend/ ./

# Copy the built frontend dist so the backend can serve it at /app (ADR-0006).
# The backend resolves frontend_dist as _BACKEND_ROOT.parent / "frontend" / "dist",
# where _BACKEND_ROOT is /app (WORKDIR). So the dist must be at /frontend/dist,
# not /app/frontend/dist.
COPY --from=frontend-build /build/dist /frontend/dist

# Copy the public landing page (plain HTML/CSS, no build) so the backend can
# serve it at /. landing_dir resolves to _BACKEND_ROOT.parent / "landing", i.e.
# /landing in the image.
COPY landing/ /landing/

# Default command: run the backend. The worker overrides this.
CMD ["uv", "run", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
