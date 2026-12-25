"""Background work: scanners first, then the AI. One at a time, to stay within a laptop's memory."""

import logging
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict

from sqlalchemy import update

from . import ai
from .analysis.engine import analyze
from .analysis.scanners import SEVERITIES
from .config import AI_MAX_EXPLAINED, AI_MAX_LINES
from .db import Finding, Scan, SessionLocal

log = logging.getLogger("codesentinel")
scanner_queue = ThreadPoolExecutor(1)
ai_queue = ThreadPoolExecutor(1)


def recover():
    """Work in progress is lost when the app stops, so mark it instead of leaving it waiting forever."""
    note = "The app was restarted before this finished."
    with SessionLocal() as db:
        db.execute(update(Scan).where(Scan.status == "scanning").values(status="failed", error=note, ai_status="off"))
        db.execute(update(Scan).where(Scan.ai_status.in_(["waiting", "running"])).values(ai_status="failed", ai_note=note))
        db.commit()


def start(scan_id: int):
    scanner_queue.submit(_scan, scan_id)


def _scan(scan_id: int):
    with SessionLocal() as db:
        scan = db.get(Scan, scan_id)
        try:
            result = analyze(scan.language, scan.code)
        except Exception:
            log.exception("Scan %s failed", scan_id)
            scan.status, scan.ai_status = "failed", "off"
            scan.error = "A scanner stopped unexpectedly. The app's log has the details."
            db.commit()
            return
        scan.findings = [Finding(**asdict(f)) for f in result.findings]
        scan.functions = [asdict(f) for f in result.functions]
        scan.score, scan.status = result.score, "done"
        db.commit()
    ai_queue.submit(_review, scan_id)


def _review(scan_id: int):
    with SessionLocal() as db:
        scan = db.get(Scan, scan_id)
        scan.ai_status = "running"
        db.commit()
        try:
            notes, failures = _review_steps(db, scan)
            scan.ai_status = "failed" if failures else "done"
            scan.ai_note = " ".join(notes + sorted(set(failures)))
        except ai.AiUnavailable as e:
            scan.ai_status, scan.ai_note = "off", str(e)
        except Exception:
            log.exception("AI review of scan %s failed", scan_id)
            scan.ai_status, scan.ai_note = "failed", "The AI step stopped unexpectedly. The app's log has the details."
        db.commit()


def _review_steps(db, scan: Scan) -> tuple[list[str], list[str]]:
    notes, failures = [], []
    if any(f.source == "parser" for f in scan.findings):
        notes.append("The AI did not look for more bugs because the code does not parse.")
    elif len(scan.code.splitlines()) > AI_MAX_LINES:
        notes.append(f"The AI did not look for more bugs because the file is longer than {AI_MAX_LINES} lines.")
    else:
        try:
            # The AI often repeats a scanner finding, on the same line or the one next to it.
            known = {f.line + i for f in scan.findings if f.category != "style" for i in (-1, 0, 1)}
            for claim in ai.find_bugs(scan.language, scan.code):
                if claim.line not in known and ai.is_real(scan.language, scan.code, claim):
                    scan.findings.append(Finding(**asdict(claim)))
                    db.commit()
        except ai.AiFailed as e:
            failures.append(str(e))
    ranked = sorted(scan.findings, key=lambda f: (SEVERITIES.index(f.severity), f.line))
    if len(ranked) > AI_MAX_EXPLAINED:
        notes.append(f"The {AI_MAX_EXPLAINED} most severe findings were explained. Ask for the others one at a time.")
    for finding in ranked[:AI_MAX_EXPLAINED]:
        try:
            explain(scan, finding)
            db.commit()
        except ai.AiFailed as e:
            failures.append(str(e))
    return notes, failures


def explain(scan: Scan, finding: Finding):
    if finding.source == "parser":
        # The local model reliably misreads syntax errors, so these have a fixed explanation.
        finding.why = (f"{scan.language.capitalize()} cannot read the file past line {finding.line}, so none of it can run. "
                       "The other scanners need code that parses, so they did not check this file.")
        finding.beginner = ("A programming language has strict grammar rules, and this line breaks one. Look at this line and the "
                            "one above it for a missing colon, bracket or quote, or wrong spaces at the start.")
        return
    answer = ai.explain(scan.language, scan.code, finding)
    finding.why, finding.beginner = answer.why.strip(), answer.beginner.strip()
