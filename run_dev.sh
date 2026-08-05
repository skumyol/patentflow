#!/usr/bin/env bash
set -euo pipefail

# Dev script: starts Postgres, runs migrations, starts backend + frontend + worker

ROOT_DIR="$(cd "$(dirname "$0")" && pwd)"

echo "=== PatentFlow Dev ==="

# Check if Postgres is running
if ! docker compose -f "$ROOT_DIR/docker-compose.yml" ps postgres | grep -q "Up\|healthy"; then
  echo "Starting Postgres..."
  docker compose -f "$ROOT_DIR/docker-compose.yml" up -d postgres
  echo "Waiting for Postgres to be healthy..."
  until docker compose -f "$ROOT_DIR/docker-compose.yml" ps postgres | grep -q "healthy"; do
    sleep 1
  done
else
  echo "Postgres already running."
fi

# Run migrations
echo "Running migrations..."
cd "$ROOT_DIR/backend"
uv run alembic upgrade head

# See run_prod.sh -- keeps the app role's password matching DATABASE_URL.
echo "Syncing app DB role..."
uv run python -m app.core.provisioning

# Apply Procrastinate schema
echo "Applying Procrastinate schema..."
uv run python -c "from app.tasks import procrastinate_app; procrastinate_app.open(); procrastinate_app.schema_manager.apply_schema(); procrastinate_app.close(); print('Done')"

# Start backend
echo "Starting backend (port 8000)..."
uv run uvicorn app.main:app --reload --port 8000 &
BACKEND_PID=$!

# Start frontend
echo "Starting frontend (port 5173)..."
cd "$ROOT_DIR/frontend"
pnpm dev &
FRONTEND_PID=$!

# Start worker
echo "Starting Procrastinate worker..."
cd "$ROOT_DIR/backend"
# `python -m procrastinate` (not the bare `procrastinate` console-script) --
# `-m` puts the current directory on sys.path so it can find the local
# `app` package; the installed entry-point script doesn't, and fails with
# a misleading "Could not load app" regardless of dotted-path syntax.
uv run python -m procrastinate --app app.tasks.procrastinate_app worker &
WORKER_PID=$!

echo ""
echo "=== All services running ==="
echo "  App:      http://localhost:5173/app/   <- open this"
echo "  API:      http://localhost:8000        (proxied via :5173, ADR-0006)"
echo "  Worker:   PID $WORKER_PID"
echo ""
echo "Press Ctrl+C to stop all."

trap "kill $BACKEND_PID $FRONTEND_PID $WORKER_PID 2>/dev/null; exit 0" INT TERM
wait
