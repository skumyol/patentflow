#!/usr/bin/env bash
set -euo pipefail

# Prod script: starts Postgres, runs migrations, starts backend + worker (no frontend dev server)
# Use --check to see if services are already running.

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

# Apply Procrastinate schema
echo "Applying Procrastinate schema..."
uv run python -c "from app.tasks import procrastinate_app; procrastinate_app.open(); procrastinate_app.schema_manager.apply_schema(); procrastinate_app.close(); print('Done')"

# Backend
echo "Starting backend (port 8000)..."
uv run uvicorn app.main:app --host 0.0.0.0 --port 8000 &
BACKEND_PID=$!

# Worker
echo "Starting Procrastinate worker..."
uv run procrastinate app.tasks:procrastinate_app worker &
WORKER_PID=$!

echo ""
echo "=== Prod services running ==="
echo "  Backend:  http://localhost:8000"
echo "  Worker:   PID $WORKER_PID"
echo ""
echo "Press Ctrl+C to stop."

trap "kill $BACKEND_PID $WORKER_PID 2>/dev/null; exit 0" INT TERM
wait
