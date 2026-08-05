#!/usr/bin/env bash
set -euo pipefail

# Prod script: Postgres, migrations, frontend build, then backend + worker.
# The backend serves the built frontend at /app (ADR-0006) -- one process,
# one port. Use --check to see if services are already running.

ROOT_DIR="$(cd "$(dirname "$0")" && pwd)"

if [[ "${1:-}" == "--check" ]]; then
  echo "Checking services..."
  if curl -sf http://localhost:8000/health > /dev/null 2>&1; then
    echo "  Backend:  RUNNING (http://localhost:8000)"
  else
    echo "  Backend:  NOT RUNNING"
  fi
  if docker compose -f "$ROOT_DIR/docker-compose.yml" ps postgres 2>/dev/null | grep -q "Up\|healthy"; then
    echo "  Postgres: RUNNING"
  else
    echo "  Postgres: NOT RUNNING"
  fi
  exit 0
fi

echo "=== PatentFlow Prod ==="

# Turns on the fail-fast check in app/core/settings.py: the backend refuses to
# start on the committed dev JWT secret / DB credentials.
export ENVIRONMENT=production

# Postgres
if ! docker compose -f "$ROOT_DIR/docker-compose.yml" ps postgres | grep -q "Up\|healthy"; then
  echo "Starting Postgres..."
  docker compose -f "$ROOT_DIR/docker-compose.yml" up -d postgres
  until docker compose -f "$ROOT_DIR/docker-compose.yml" ps postgres | grep -q "healthy"; do
    sleep 1
  done
else
  echo "Postgres already running."
fi

# Migrations
echo "Running migrations..."
cd "$ROOT_DIR/backend"
uv run alembic upgrade head

# Sync the app role's password with DATABASE_URL. The migration only creates
# the role, so without this a rotated password leaves the app booting fine and
# then failing on its first query.
echo "Syncing app DB role..."
uv run python -m app.core.provisioning

# Apply Procrastinate schema
echo "Applying Procrastinate schema..."
uv run python -c "from app.tasks import procrastinate_app; procrastinate_app.open(); procrastinate_app.schema_manager.apply_schema(); procrastinate_app.close(); print('Done')"

# Frontend build -- the backend serves it at /app (ADR-0006), so this has to
# happen before the backend starts or the mount is skipped.
echo "Building frontend..."
cd "$ROOT_DIR/frontend"
pnpm install --frozen-lockfile
pnpm build

# Backend
cd "$ROOT_DIR/backend"
echo "Starting backend (port 8000)..."
uv run uvicorn app.main:app --host 0.0.0.0 --port 8000 &
BACKEND_PID=$!

# Worker
echo "Starting Procrastinate worker..."
cd "$ROOT_DIR/backend"
# See run_dev.sh for why this is `python -m procrastinate`, not the bare
# `procrastinate` console-script.
uv run python -m procrastinate --app app.tasks.procrastinate_app worker &
WORKER_PID=$!

echo ""
echo "=== Prod services running ==="
echo "  App:      http://localhost:8000/app/   <- open this"
echo "  API:      http://localhost:8000        (same process, ADR-0006)"
echo "  Worker:   PID $WORKER_PID"
echo ""
echo "Press Ctrl+C to stop."

trap "kill $BACKEND_PID $WORKER_PID 2>/dev/null; exit 0" INT TERM
wait
