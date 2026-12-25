import re
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from dataclasses import asdict
from pathlib import Path
from typing import Annotated

from fastapi import Cookie, FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from . import ai, auth, github, jobs, report, sandbox
from .analysis.engine import analyze
from .analysis.language import detect_language
from .analysis.scanners import SEVERITIES, SUFFIX
from .auth import CurrentUser, Db
from .config import MAX_BYTES
from .db import Base, Finding, Fix, Project, Scan, User, engine

WEB = Path(__file__).parents[2] / "frontend" / "dist"


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(engine)
    jobs.recover()
    yield


app = FastAPI(title="CodeSentinel AI", lifespan=lifespan)


def _answers(status: int):
    async def handler(request: Request, error: Exception):
        return JSONResponse({"detail": str(error)}, status)
    return handler


for error, code in {ai.AiUnavailable: 503, sandbox.SandboxUnavailable: 503, ai.AiFailed: 502, github.GithubError: 502}.items():
    app.add_exception_handler(error, _answers(code))


class Register(BaseModel):
    email: str = Field(pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$", max_length=254)
    password: str = Field(min_length=8, max_length=200)


class Credentials(BaseModel):
    email: str
    password: str


class NewProject(BaseModel):
    name: str = Field(min_length=1, max_length=80, pattern=r"\S")


class NewScan(BaseModel):
    filename: str = Field("", max_length=200)
    code: str


class Tests(BaseModel):
    tests: str = Field(min_length=1, max_length=MAX_BYTES)


class GithubFiles(BaseModel):
    url: str


class GithubFile(BaseModel):
    url: str
    path: str


def owned(db, user: User, model, record_id: int):
    query = select(model).where(model.id == record_id, Project.user_id == user.id)
    if model is Fix:
        query = query.join(Finding, Fix.finding_id == Finding.id)
    if model in {Fix, Finding}:
        query = query.join(Scan, Finding.scan_id == Scan.id)
    if model is not Project:
        query = query.join(Project, Scan.project_id == Project.id)
    record = db.scalar(query)
    if record is None:
        raise HTTPException(404, "Not found.")
    return record


def fix_json(fix: Fix) -> dict:
    return {k: getattr(fix, k) for k in ["id", "code", "rationale", "resolved", "new_findings", "tests", "results", "accepted_scan_id"]}


def finding_json(f: Finding) -> dict:
    keys = ["id", "source", "rule", "title", "severity", "category", "line", "message", "evidence", "cwe", "why", "beginner"]
    return {k: getattr(f, k) for k in keys} | {"fix": fix_json(f.fixes[-1]) if f.fixes else None}


def scan_summary(scan: Scan) -> dict:
    counts = Counter(f.severity for f in scan.findings)
    return {k: getattr(scan, k) for k in ["id", "project_id", "filename", "language", "status", "score", "ai_status", "created_at"]} | {
        "counts": {s: counts[s] for s in SEVERITIES}}


def scan_json(scan: Scan) -> dict:
    ranked = sorted(scan.findings, key=lambda f: (SEVERITIES.index(f.severity), f.line))
    return scan_summary(scan) | {k: getattr(scan, k) for k in ["code", "error", "functions", "ai_note"]} | {
        "project_name": scan.project.name, "findings": [finding_json(f) for f in ranked]}


@app.post("/api/auth/register", status_code=201)
def register(body: Register, db: Db, response: Response):
    user = User(email=body.email.lower(), password_hash=auth.hash_password(body.password))
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        raise HTTPException(409, "An account with this email already exists.") from None
    auth.sign_in(db, user, response)
    return {"email": user.email}


@app.post("/api/auth/login")
def login(body: Credentials, db: Db, response: Response):
    user = db.scalar(select(User).where(User.email == body.email.strip().lower()))
    if not user or not auth.check_password(body.password, user.password_hash):
        raise HTTPException(401, "The email or password is wrong.")
    auth.sign_in(db, user, response)
    return {"email": user.email}


@app.post("/api/auth/logout", status_code=204)
def logout(db: Db, response: Response, token: Annotated[str | None, Cookie(alias=auth.COOKIE)] = None):
    auth.sign_out(db, token, response)


@app.get("/api/auth/me")
def me(user: CurrentUser):
    return {"email": user.email}


@app.get("/api/status")
def status():
    (ai_ready, ai_note), (sandbox_ready, sandbox_note) = ai.status(), sandbox.status()
    return {"ai": {"ready": ai_ready, "note": ai_note}, "sandbox": {"ready": sandbox_ready, "note": sandbox_note}}


@app.get("/api/projects")
def list_projects(user: CurrentUser, db: Db):
    projects = db.scalars(select(Project).where(Project.user_id == user.id).order_by(Project.id.desc()))
    return [{"id": p.id, "name": p.name, "scans": len(p.scans), "latest": scan_summary(p.scans[-1]) if p.scans else None}
            for p in projects]


@app.post("/api/projects", status_code=201)
def create_project(body: NewProject, user: CurrentUser, db: Db):
    project = Project(user_id=user.id, name=body.name.strip())
    db.add(project)
    db.commit()
    return {"id": project.id, "name": project.name}


@app.get("/api/projects/{project_id}")
def get_project(project_id: int, user: CurrentUser, db: Db):
    project = owned(db, user, Project, project_id)
    return {"id": project.id, "name": project.name, "scans": [scan_summary(s) for s in project.scans]}


def _create_scan(db, project_id: int, filename: str, language: str, code: str) -> dict:
    scan = Scan(project_id=project_id, filename=filename, language=language, code=code)
    db.add(scan)
    db.commit()
    jobs.start(scan.id)
    return scan_json(scan)


@app.post("/api/projects/{project_id}/scans", status_code=201)
def create_scan(project_id: int, body: NewScan, user: CurrentUser, db: Db):
    project = owned(db, user, Project, project_id)
    if len(body.code.encode(errors="replace")) > MAX_BYTES:
        raise HTTPException(413, "The file is larger than 100 KB.")
    if not body.code.strip() or "\x00" in body.code:
        raise HTTPException(422, "Add some code first." if not body.code.strip() else "This does not look like a text file.")
    filename = body.filename.strip().replace("\x00", "")
    language = detect_language(filename, body.code)
    if not language:
        raise HTTPException(422, "Only Python and JavaScript files are supported.")
    # An invisible byte-order mark or form feed would break the scan or shift its line numbers.
    code = body.code.removeprefix("\ufeff").replace("\r\n", "\n").replace("\f", "")
    return _create_scan(db, project.id, filename or f"pasted{SUFFIX[language]}", language, code)


@app.get("/api/scans/{scan_id}")
def get_scan(scan_id: int, user: CurrentUser, db: Db):
    return scan_json(owned(db, user, Scan, scan_id))


@app.get("/api/scans/{scan_id}/report")
def get_report(scan_id: int, user: CurrentUser, db: Db):
    scan = owned(db, user, Scan, scan_id)
    name = re.sub(r"[^\w.-]+", "-", scan.filename)
    return HTMLResponse(report.render(scan), headers={
        "Content-Disposition": f'attachment; filename="codesentinel-{name}-{scan.id}.html"',
        "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'"})


@app.post("/api/findings/{finding_id}/explain")
def explain_finding(finding_id: int, user: CurrentUser, db: Db):
    finding = owned(db, user, Finding, finding_id)
    jobs.explain(db.get(Scan, finding.scan_id), finding)
    db.commit()
    return finding_json(finding)


@app.post("/api/findings/{finding_id}/fix", status_code=201)
def create_fix(finding_id: int, user: CurrentUser, db: Db):
    finding = owned(db, user, Finding, finding_id)
    scan = db.get(Scan, finding.scan_id)
    proposed = ai.propose_fix(scan.language, scan.code, finding)
    before = Counter(f.rule for f in scan.findings if f.source != "ai")
    after = analyze(scan.language, proposed.code).findings
    counts = Counter(f.rule for f in after)
    # A file that did not parse was never scanned, so nothing found now is new.
    added = [] if finding.source == "parser" else [f"{f.title} (line {f.line})" for f in after if counts[f.rule] > before[f.rule]]
    fix = Fix(finding_id=finding.id, code=proposed.code, rationale=proposed.rationale, new_findings=added,
              resolved=None if finding.source == "ai" else counts[finding.rule] < before[finding.rule])
    db.add(fix)
    db.commit()
    return fix_json(fix)


def _fix_scan(db, fix: Fix) -> tuple[Finding, Scan]:
    finding = db.get(Finding, fix.finding_id)
    return finding, db.get(Scan, finding.scan_id)


def _python_only(scan: Scan):
    if scan.language != "python":
        raise HTTPException(422, "Tests can only run for Python code.")


@app.post("/api/fixes/{fix_id}/tests")
def draft_tests(fix_id: int, user: CurrentUser, db: Db):
    fix = owned(db, user, Fix, fix_id)
    finding, scan = _fix_scan(db, fix)
    _python_only(scan)
    fix.tests, fix.results = ai.draft_tests(scan.code, fix.code, finding), None
    db.commit()
    return fix_json(fix)


@app.post("/api/fixes/{fix_id}/run")
def run_fix_tests(fix_id: int, body: Tests, user: CurrentUser, db: Db):
    fix = owned(db, user, Fix, fix_id)
    _, scan = _fix_scan(db, fix)
    _python_only(scan)
    with ThreadPoolExecutor(2) as pool:
        original, fixed = pool.map(lambda code: sandbox.run_tests(code, body.tests), [scan.code, fix.code])
    fix.tests, fix.results = body.tests, {"original": asdict(original), "fixed": asdict(fixed)}
    db.commit()
    return fix_json(fix)


@app.post("/api/fixes/{fix_id}/accept", status_code=201)
def accept_fix(fix_id: int, user: CurrentUser, db: Db):
    fix = owned(db, user, Fix, fix_id)
    _, scan = _fix_scan(db, fix)
    new = _create_scan(db, scan.project_id, scan.filename, scan.language, fix.code)
    fix.accepted_scan_id = new["id"]
    db.commit()
    return new


def _github(call, *args):
    try:
        return call(*args)
    except ValueError as e:
        raise HTTPException(422, str(e)) from None


@app.post("/api/github/files")
def github_files(body: GithubFiles, user: CurrentUser):
    return {"files": _github(github.list_files, body.url)}


@app.post("/api/github/file")
def github_file(body: GithubFile, user: CurrentUser):
    return {"filename": body.path.rsplit("/", 1)[-1], "code": _github(github.read_file, body.url, body.path)}


if WEB.exists():
    app.mount("/assets", StaticFiles(directory=WEB / "assets"))

    @app.get("/{path:path}")
    def web(path: str):
        if path.startswith("api/"):
            raise HTTPException(404, "Not found.")
        file = (WEB / path).resolve()
        return FileResponse(file if path and file.is_relative_to(WEB) and file.is_file() else WEB / "index.html")
