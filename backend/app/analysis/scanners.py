"""Runs the scanners on one file and converts their output to Finding objects."""

import json
import re
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, replace
from pathlib import Path

BIN = Path(sys.executable).parent
RULES = Path(__file__).parents[2] / "rules"
SEVERITIES = ["high", "medium", "low", "info"]
SUFFIX = {"python": ".py", "javascript": ".js"}
PYLINT_BUGS = {"dangerous-default-value", "broad-exception-caught", "bare-except", "unreachable",
               "modified-iterating-list", "self-assigning-variable", "comparison-with-callable",
               "unbalanced-tuple-unpacking", "cell-var-from-loop", "lost-exception", "expression-not-assigned"}
TITLES = {
    "hardcoded_password_string": "Password in the code", "hardcoded_password_funcarg": "Password in the code",
    "hardcoded_password_default": "Password in the code", "hardcoded_sql_expressions": "Possible SQL injection",
    "subprocess_popen_with_shell_equals_true": "Command injection risk", "subprocess-shell-true": "Command injection risk",
    "start_process_with_a_shell": "Command injection risk", "blacklist": "Risky function",
    "try_except_pass": "Error ignored", "dangerous-default-value": "Default value shared between calls",
}


@dataclass
class Finding:
    source: str
    rule: str
    title: str
    severity: str
    category: str
    line: int
    message: str
    evidence: str = ""
    cwe: int | None = None


def _run(command: list[str], folder: str) -> dict:
    env = {"HOME": folder, "PATH": f"{BIN}:/usr/bin:/bin", "SEMGREP_ENABLE_VERSION_CHECK": "0", "PYTHONUTF8": "1"}
    done = subprocess.run(command, cwd=folder, env=env, capture_output=True, text=True, timeout=90)
    try:
        return json.loads(done.stdout)
    except json.JSONDecodeError:
        raise RuntimeError(f"{Path(command[0]).name} failed: {(done.stderr or done.stdout)[-500:]}") from None


def _title(rule: str) -> str:
    return TITLES.get(rule) or rule.replace("-", " ").replace("_", " ").capitalize()


def pylint(path: Path) -> list[Finding]:
    report = _run([str(BIN / "pylint"), "--rcfile=/dev/null", "--persistent=n", "--output-format=json2",
                   "--disable=C,R,import-error,no-name-in-module", path.name], str(path.parent))
    found = []
    for m in report["messages"]:
        error = m["type"] in {"error", "fatal"}
        bug = error or m["symbol"] in PYLINT_BUGS
        found.append(Finding("pylint", m["symbol"], _title(m["symbol"]),
                             "high" if error else "medium" if bug else "low",
                             "bug" if bug else "style", m["line"], m["message"]))
    return found


def bandit(path: Path) -> list[Finding]:
    # These three flag every use of subprocess, even a correct one. B602 and B605 report the risky calls.
    report = _run([str(BIN / "bandit"), "-q", "-f", "json", "-s", "B404,B603,B607", path.name], str(path.parent))
    return [Finding("bandit", r["test_name"], _title(r["test_name"]), r["issue_severity"].lower(), "security",
                    r["line_number"], r["issue_text"], cwe=r["issue_cwe"].get("id"))
            for r in report["results"]]


def semgrep(path: Path, language: str) -> list[Finding]:
    configs = [RULES / "custom.yml", RULES / "registry" / f"{language}.yml"]
    report = _run([str(BIN / "semgrep"), "scan", "--metrics=off", "--json", "--quiet", "--no-git-ignore",
                   *(f"--config={c}" for c in configs if c.exists()), path.name], str(path.parent))
    found = []
    for r in report["results"]:
        extra, rule = r["extra"], r["check_id"].rsplit(".", 1)[-1]
        meta = extra.get("metadata", {})
        cwe = meta.get("cwe") or ""
        number = re.search(r"\d+", cwe[0] if isinstance(cwe, list) else cwe)
        category = {"security": "security", "correctness": "bug"}.get(meta.get("category"), "style")
        severity = {"CRITICAL": "high", "ERROR": "high", "HIGH": "high", "WARNING": "medium", "MEDIUM": "medium"}
        found.append(Finding("semgrep", rule, meta.get("title") or _title(rule), severity.get(extra["severity"], "low"), category,
                             r["start"]["line"], extra["message"], cwe=int(number[0]) if number else None))
    return found


def merge(findings: list[Finding]) -> list[Finding]:
    """One finding per line and weakness, keeping the most severe and naming every tool."""
    merged: dict[tuple, Finding] = {}
    for f in sorted(findings, key=lambda f: SEVERITIES.index(f.severity)):
        key = (f.line, f.cwe or f.rule)
        first = merged.setdefault(key, f)
        sources = sorted({*first.source.split(", "), f.source})
        merged[key] = replace(first, source=", ".join(sources))
    return sorted(merged.values(), key=lambda f: (SEVERITIES.index(f.severity), f.line))


def scan(language: str, code: str) -> list[Finding]:
    with tempfile.TemporaryDirectory() as folder, ThreadPoolExecutor() as pool:
        path = Path(folder) / f"submission{SUFFIX[language]}"
        path.write_text(code)
        jobs = [pool.submit(semgrep, path, language)]
        if language == "python":
            jobs += [pool.submit(pylint, path), pool.submit(bandit, path)]
        findings = merge([f for job in jobs for f in job.result()])
    lines = code.splitlines()
    return [replace(f, evidence=lines[f.line - 1].strip() if f.line <= len(lines) else "") for f in findings]
