from datetime import UTC, datetime

import time

import pytest

from app import github, jobs, report
from app.analysis.scanners import Finding as Found
from app.analysis.engine import Analysis
from app.db import Finding, Fix, Project, Scan, SessionLocal

SLIDE_8 = "def average(values):\n    total = sum(values)\n    return total / len(values)\n\naverage([])\n"


@pytest.fixture
def quick_scan(monkeypatch):
    """Replaces the real scanners, which have their own tests."""
    def fake(language, code):
        return Analysis([Found("pylint", "rule", "Title", "high", "bug", 1, "Message", code.splitlines()[0])], [], 85)
    monkeypatch.setattr(jobs, "analyze", fake)


def project(client, name="Demo"):
    return client.post("/api/projects", json={"name": name}).json()["id"]


def submit(client, code=SLIDE_8, filename="average.py", project_id=None):
    return client.post(f"/api/projects/{project_id or project(client)}/scans", json={"filename": filename, "code": code})


def wait(client, scan_id, until=lambda s: s["ai_status"] in {"done", "off", "failed"}):
    for _ in range(300):
        scan = client.get(f"/api/scans/{scan_id}").json()
        if until(scan) or scan["status"] == "failed":
            return scan
        time.sleep(0.1)
    raise AssertionError(f"scan did not finish: {scan}")


def test_register_login_logout(new_client):
    client = new_client()
    assert client.get("/api/auth/me").json() == {"email": client.email}
    client.post("/api/auth/logout")
    assert client.get("/api/auth/me").status_code == 401
    wrong = {"email": client.email, "password": "wrong password"}
    assert client.post("/api/auth/login", json=wrong).status_code == 401
    right = {"email": client.email.upper(), "password": "correct horse"}
    assert client.post("/api/auth/login", json=right).status_code == 200
    assert client.get("/api/auth/me").status_code == 200


def test_register_rejects_duplicates_and_weak_input(new_client):
    client = new_client()
    assert client.post("/api/auth/register", json={"email": client.email, "password": "correct horse"}).status_code == 409
    assert client.post("/api/auth/register", json={"email": "a@b.test", "password": "short"}).status_code == 422
    assert client.post("/api/auth/register", json={"email": "nope", "password": "correct horse"}).status_code == 422


def test_cookie_is_protected(new_client):
    client = new_client(sign_in=False)
    r = client.post("/api/auth/register", json={"email": client.email, "password": "correct horse"})
    cookie = r.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=lax" in cookie


def test_everything_needs_a_login(new_client):
    client = new_client(sign_in=False)
    for path in ["/api/projects", "/api/projects/1", "/api/scans/1", "/api/scans/1/report"]:
        assert client.get(path).status_code == 401
    for path in ["/api/projects", "/api/projects/1/scans", "/api/findings/1/fix", "/api/fixes/1/tests",
                 "/api/fixes/1/run", "/api/fixes/1/accept", "/api/github/files", "/api/github/file"]:
        assert client.post(path, json={}).status_code == 401


def test_other_users_data_is_not_found(new_client):
    owner, other = new_client(), new_client()
    project_id = project(owner)
    with SessionLocal() as db:
        scan = Scan(project_id=project_id, filename="a.py", language="python", code="x", status="done")
        finding = Finding(source="pylint", rule="r", title="t", severity="low", category="bug", line=1, message="m", evidence="x")
        fix = Fix(code="y", rationale="r", tests="")
        finding.fixes.append(fix)
        scan.findings.append(finding)
        db.add(scan)
        db.commit()
        ids = scan.id, finding.id, fix.id
    assert owner.get(f"/api/scans/{ids[0]}").status_code == 200
    for path in [f"/api/projects/{project_id}", f"/api/scans/{ids[0]}", f"/api/scans/{ids[0]}/report"]:
        assert other.get(path).status_code == 404
    assert submit(other, project_id=project_id).status_code == 404
    for path in [f"/api/findings/{ids[1]}/fix", f"/api/fixes/{ids[2]}/tests", f"/api/fixes/{ids[2]}/accept"]:
        assert other.post(path).status_code == 404
    assert other.post(f"/api/fixes/{ids[2]}/run", json={"tests": "x"}).status_code == 404
    assert other.get("/api/projects").json() == []


def test_scan_with_real_scanners(client, ollama):
    response = submit(client)
    assert response.status_code == 201
    scan = wait(client, response.json()["id"])
    assert (scan["status"], scan["ai_status"], scan["language"]) == ("done", "done", "python")
    [bug] = [f for f in scan["findings"] if f["category"] == "bug"]
    assert (bug["rule"], bug["line"], bug["why"]) == ("division-by-length", 3, "Because.")
    assert scan["functions"][0]["time"] == "O(n)"
    history = client.get(f"/api/projects/{scan['project_id']}").json()["scans"]
    assert [(s["filename"], s["score"]) for s in history] == [("average.py", scan["score"])]


@pytest.mark.parametrize("filename,code,status", [
    ("a.java", "class A {}", 422),
    ("a.py", "", 422),
    ("a.py", "   \n", 422),
    ("a.py", "x = '\x00'", 422),
    ("a.py", "x" * 100_001, 413),
    ("a.py", "é" * 60_000, 413),
])
def test_bad_submissions(client, filename, code, status):
    assert submit(client, code, filename).status_code == status


def test_report_escapes_code(client, ollama, quick_scan):
    attack = "x = '<script>alert(1)</script>'\n"
    scan = wait(client, submit(client, attack, "<img src=x>.py").json()["id"])
    report = client.get(f"/api/scans/{scan['id']}/report")
    assert report.status_code == 200
    assert "<script" not in report.text and "<img" not in report.text
    assert "&lt;script&gt;alert(1)" in report.text
    assert report.headers["content-disposition"].startswith("attachment")


def test_scanner_crash_is_reported(client, monkeypatch):
    def crash(language, code):
        raise RuntimeError("semgrep failed")
    monkeypatch.setattr(jobs, "analyze", crash)
    scan = wait(client, submit(client).json()["id"])
    assert (scan["status"], scan["ai_status"]) == ("failed", "off")


def test_restart_marks_unfinished_scans(client):
    with SessionLocal() as db:
        scan = Scan(project_id=project(client), filename="a.py", language="python", code="x", status="scanning")
        reviewing = Scan(project_id=project(client), filename="a.py", language="python", code="x", status="done", ai_status="running")
        db.add_all([scan, reviewing])
        db.commit()
        jobs.recover()
        db.refresh(scan)
        db.refresh(reviewing)
        assert (scan.status, scan.ai_status) == ("failed", "off")
        assert (reviewing.status, reviewing.ai_status) == ("done", "failed")


@pytest.mark.parametrize("url", [
    "https://evil.example/owner/repo", "http://127.0.0.1:5432/a/b", "https://github.com/owner",
    "https://github.com@evil.example/a/b", "file:///etc/passwd", "https://github.com/a/../../x",
])
def test_only_github_links(client, url):
    assert client.post("/api/github/files", json={"url": url}).status_code == 422


def test_github_link_forms():
    assert github.parse("https://github.com/psf/requests") == ("psf", "requests", "HEAD", "")
    assert github.parse("https://github.com/psf/requests.git/") == ("psf", "requests", "HEAD", "")
    assert github.parse("https://github.com/psf/requests/blob/main/src/requests/api.py") == (
        "psf", "requests", "main", "src/requests/api.py")


def test_invisible_characters_are_removed(client, ollama, quick_scan):
    scan = submit(client, "\ufeffimport os\r\n\fx = os.name\n").json()
    assert scan["code"] == "import os\nx = os.name\n"


def test_new_tests_clear_the_old_results(client, ollama):
    project_id = project(client)
    with SessionLocal() as db:
        fix = Fix(code="def f():\n    return 1\n", rationale="r", tests="old", results={"original": {}, "fixed": {}})
        finding = Finding(source="pylint", rule="r", title="t", severity="low", category="bug", line=1, message="m", evidence="x", fixes=[fix])
        db.add(Scan(project_id=project_id, filename="a.py", language="python", code="def f():\n    return 2\n", status="done", findings=[finding]))
        db.commit()
        fix_id = fix.id
    ollama.reply = lambda p: {"tests": "def test_f():\n    assert f() == 1"}
    assert client.post(f"/api/fixes/{fix_id}/tests").json()["results"] is None


def test_report_shows_code_words_and_plain_results():
    results = {"original": {"status": "error", "passed": 0, "failed": 1}, "fixed": {"status": "passed", "passed": 4, "failed": 0}}
    finding = Finding(source="semgrep", rule="r", title="t", severity="medium", category="bug", line=1, message="`<b>` is empty",
                      evidence="x", fixes=[Fix(code="y", rationale="r", results=results)])
    text = report.render(Scan(filename="a.py", language="python", code="x", status="done", score=93, functions=[], ai_status="done",
                              ai_note="", created_at=datetime.now(UTC), findings=[finding]))
    assert "<code>&lt;b&gt;</code> is empty" in text
    assert "original code: stopped with an error." in text and "fixed code: passed (4 passed, 0 failed)." in text
