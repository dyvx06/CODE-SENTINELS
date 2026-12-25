#!/bin/bash
# Installs what CodeSentinel AI needs inside this folder. Safe to run again.
set -e
cd "$(dirname "$0")"
MODEL="${OLLAMA_MODEL:-qwen3.5:4b}"
for tool in python3 npm psql docker ollama; do
  command -v $tool >/dev/null || { echo "Install $tool first. See README.md."; exit 1; }
done
python3 -c 'import sys; sys.exit(sys.version_info < (3, 12))' || { echo "Python 3.12 or newer is needed. See README.md."; exit 1; }

echo "1/5 Python packages"
# Rebuilt every time, because the tools in it stop working when this folder moves.
python3 -m venv --clear backend/.venv
backend/.venv/bin/pip install -q -r backend/requirements.txt

echo "2/5 Semgrep rule packs"
mkdir -p backend/rules/registry
for language in python javascript; do
  curl -sfL "https://semgrep.dev/c/p/$language" -o "backend/rules/registry/$language.yml"
done

echo "3/5 Web interface"
(cd frontend && npm install --no-fund --no-audit --silent && npm run build --silent)

echo "4/5 Database and test sandbox"
psql -h localhost -d postgres -Atc "SELECT 1 FROM pg_database WHERE datname = 'codesentinel'" | grep -q 1 || createdb -h localhost codesentinel
docker build -q -t codesentinel-sandbox sandbox

echo "5/5 AI model ($MODEL)"
if ! curl -sf http://127.0.0.1:11434/api/version >/dev/null; then
  ollama serve >/dev/null 2>&1 &
  trap "kill $!" EXIT
  until curl -sf http://127.0.0.1:11434/api/version >/dev/null; do sleep 1; done
fi
ollama pull "$MODEL"
echo "Done. Start the app with ./run.sh"
