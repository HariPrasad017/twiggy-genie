#!/bin/sh
set -e

cd /app/backend

echo "[Twiggy Genie] Waiting for database readiness..."
python -c "from app.database import wait_for_db; wait_for_db()"

echo "[Twiggy Genie] Running Alembic migrations..."
alembic upgrade head

echo "[Twiggy Genie] Seeding dataset (idempotent)..."
python -m app.seed

echo "[Twiggy Genie] Starting FastAPI server..."
exec uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-8000}"
