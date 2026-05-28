#!/bin/bash
# Start the SSAI Analysis Platform backend
set -e

cd "$(dirname "$0")/../backend"

# Activate virtual environment if exists
if [ -d ".venv" ]; then
    source .venv/bin/activate
fi

# Ensure .env exists
if [ ! -f "../.env" ]; then
    cp ../.env.example ../.env
    echo "Created .env from .env.example — please edit database credentials"
fi

echo "Starting FastAPI server..."
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
