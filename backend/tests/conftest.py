import json
import os
import threading
import uuid
from http.server import BaseHTTPRequestHandler, HTTPServer

import psycopg
import pytest

DB = f"codesentinel_test_{uuid.uuid4().hex[:10]}"
HOST = os.environ.get("PGHOST", "localhost")
os.environ["DATABASE_URL"] = f"postgresql+psycopg://{HOST}/{DB}"


class FakeOllama:
    """Answers /api/chat with `reply(prompt)`: a dict is sent as JSON, a string as is."""

    def __init__(self):
        self.reply = lambda prompt: {"bugs": [], "why": "Because.", "beginner": "Think of it like this."}
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                answer = fake.reply(body["messages"][-1]["content"])
                content = answer if isinstance(answer, str) else json.dumps(answer)
                data = json.dumps({"message": {"content": content}, "done_reason": "stop"}).encode()
                self.send_response(200)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, *args):
                pass

        self.server = HTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()


@pytest.fixture
def ollama(monkeypatch):
    from app import config

    fake = FakeOllama()
    monkeypatch.setattr(config, "OLLAMA_URL", fake.url)
    yield fake
    fake.server.shutdown()


@pytest.fixture(scope="session")
def database():
    with psycopg.connect(f"postgresql://{HOST}/postgres", autocommit=True) as admin:
        admin.execute(f'CREATE DATABASE "{DB}"')
        yield
        from app.db import engine
        engine.dispose()
        admin.execute(f'DROP DATABASE "{DB}" WITH (FORCE)')


@pytest.fixture
def new_client(database):
    """A function that returns a signed-in browser for a new user."""
    from fastapi.testclient import TestClient

    from app.main import app

    with TestClient(app):
        def make(sign_in=True):
            client = TestClient(app)
            client.email = f"{uuid.uuid4().hex[:8]}@example.test"
            if sign_in:
                body = {"email": client.email, "password": "correct horse"}
                assert client.post("/api/auth/register", json=body).status_code == 201
            return client

        yield make


@pytest.fixture
def client(new_client):
    return new_client()
