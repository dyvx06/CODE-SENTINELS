#!/bin/bash
# Starts CodeSentinel AI at http://localhost:8000
cd "$(dirname "$0")"
if ! backend/.venv/bin/uvicorn --version >/dev/null 2>&1 || [ ! -d frontend/dist ]; then
  echo "Run ./setup.sh first. This is also needed after moving this folder."; exit 1
fi
if ! pg_isready -q -h localhost; then
  echo "PostgreSQL is not running. Start it (for example: sudo service postgresql start) and try again."; exit 1
fi
if ! curl -sf http://127.0.0.1:11434/api/version >/dev/null; then
  if command -v ollama >/dev/null; then
    echo "Starting Ollama."
    ollama serve >/dev/null 2>&1 &
    trap "kill $!" EXIT
  else
    echo "Ollama is not installed, so the AI step will be off."
  fi
fi
docker info >/dev/null 2>&1 || echo "Docker is not running, so tests for fixes will be off. Open Docker Desktop to turn them on."
echo "CodeSentinel AI: http://localhost:8000 (press Ctrl+C to stop)"
backend/.venv/bin/uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000 --log-level warning
