import os

DATABASE_URL = os.environ.get("DATABASE_URL", "postgresql+psycopg://localhost/codesentinel")
OLLAMA_URL = os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434")
OLLAMA_MODEL = os.environ.get("OLLAMA_MODEL", "qwen3.5:4b")
MAX_BYTES = 100_000
AI_MAX_LINES = 400
AI_MAX_EXPLAINED = 10
