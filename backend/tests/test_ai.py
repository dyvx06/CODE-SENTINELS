import pytest

from app import ai, config, jobs
from app.analysis.engine import Analysis
from app.analysis.scanners import Finding
from tests.test_api import SLIDE_8, submit, wait

BUG = Finding("semgrep", "division-by-length", "Division by length", "medium", "bug", 3, "Empty input fails.",
              "return total / len(values)", 369)
METHOD = '''import os


class Stats:
    """Keeps numbers."""

    def average(self, values):
        return sum(values) / len(values)

    def other(self):
        return 1
'''
FIXED_METHOD = "def average(self, values):\n    if not values:\n        return 0\n    return sum(values) / len(values)"


@pytest.fixture
def no_scanners(monkeypatch):
    monkeypatch.setattr(jobs, "analyze", lambda language, code: Analysis([BUG], [], 93))


def bug(line, quote):
    return {"line": line, "quote": quote, "title": "T", "severity": "high", "message": "M"}


def test_ai_bug_must_quote_the_file(ollama):
    ollama.reply = lambda p: {"bugs": [bug(1, "this line does not exist"), bug(9, "return total / len(values)")]}
    [found] = ai.find_bugs("python", SLIDE_8)
    assert (found.line, found.source, found.evidence) == (3, "ai", "return total / len(values)")


def test_ai_quote_may_include_the_line_number(ollama):
    ollama.reply = lambda p: {"bugs": [bug(3, "3: return total / len(values)")]}
    assert ai.find_bugs("python", SLIDE_8)[0].line == 3


def test_fix_replaces_only_the_method(ollama):
    ollama.reply = lambda p: {"replacement": f"```python\n{FIXED_METHOD}\n```", "imports": [], "rationale": "Checks first."}
    finding = Finding("semgrep", "r", "t", "medium", "bug", 8, "m")
    fix = ai.propose_fix("python", METHOD, finding)
    before, after = METHOD.split("    def average")[0], METHOD.split("len(values)\n")[1]
    assert fix.code.startswith(before) and fix.code.endswith(after)
    assert "    def average(self, values):\n        if not values:\n            return 0\n" in fix.code


def test_fix_adds_missing_imports_after_the_docstring(ollama):
    code = '"""Doc."""\nfrom __future__ import annotations\n\nPASSWORD = "hunter2"\n'
    ollama.reply = lambda p: {"replacement": 'PASSWORD = os.environ["PASSWORD"]', "imports": ["import os"], "rationale": "r"}
    fix = ai.propose_fix("python", code, Finding("bandit", "r", "t", "low", "security", 4, "m"))
    assert fix.code == '"""Doc."""\nfrom __future__ import annotations\nimport os\n\nPASSWORD = os.environ["PASSWORD"]\n'


@pytest.mark.parametrize("replacement,reason", [
    ("def average(self, values:\n    return 0", "not valid"),
    ("def mean(self, values):\n    return 0", "renamed"),
    ("def average(self, values):\n    return sum(values) / len(values)", "no change"),
])
def test_bad_fixes_are_rejected(ollama, replacement, reason):
    ollama.reply = lambda p: {"replacement": replacement, "imports": [], "rationale": "r"}
    with pytest.raises(ai.AiFailed, match=reason):
        ai.propose_fix("python", METHOD, Finding("semgrep", "r", "t", "medium", "bug", 8, "m"))


def test_drafted_tests_import_the_function(ollama):
    ollama.reply = lambda p: {"tests": "def test_empty():\n    assert average([]) == 0"}
    tests = ai.draft_tests(SLIDE_8, SLIDE_8.replace("    total", "    if not values:\n        return 0\n    total"), BUG)
    assert tests.startswith("from solution import average\n")


def test_malformed_answer_keeps_scanner_findings(client, ollama, no_scanners):
    ollama.reply = lambda p: "{ not json"
    scan = wait(client, submit(client).json()["id"])
    assert (scan["status"], scan["ai_status"]) == ("done", "failed")
    assert [f["rule"] for f in scan["findings"]] == ["division-by-length"]


def test_no_ollama_turns_ai_off(client, monkeypatch, no_scanners):
    monkeypatch.setattr(config, "OLLAMA_URL", "http://127.0.0.1:9")
    scan = wait(client, submit(client).json()["id"])
    assert (scan["status"], scan["ai_status"]) == ("done", "off")
    assert "Ollama" in scan["ai_note"]
    assert client.post(f"/api/findings/{scan['findings'][0]['id']}/fix").status_code == 503


def test_ai_bugs_are_added_without_repeating_the_scanners(client, ollama, no_scanners):
    ollama.reply = lambda p: {"bugs": [bug(3, "return total / len(values)"), bug(2, "total = sum(values)"), bug(5, "average([])")],
                              "why": "w", "beginner": "b", "trace": "t", "verdict": "crash"}
    scan = wait(client, submit(client).json()["id"])
    assert [(f["source"], f["line"], f["why"]) for f in scan["findings"]] == [("ai", 5, "w"), ("semgrep", 3, "w")]
    assert scan["score"] == 93


@pytest.mark.parametrize("verdict", ["claim is false", "deliberate choice by the author"])
def test_ai_bugs_rejected_on_a_second_look_are_dropped(client, ollama, no_scanners, verdict):
    ollama.reply = lambda p: {"bugs": [bug(5, "average([])")], "why": "w", "beginner": "b", "trace": "t", "verdict": verdict}
    scan = wait(client, submit(client).json()["id"])
    assert [f["source"] for f in scan["findings"]] == ["semgrep"]
    assert scan["ai_status"] == "done"


def test_long_files_skip_the_ai_bug_search(client, ollama, no_scanners):
    ollama.reply = lambda p: {"bugs": [bug(1, "x = 1")], "why": "w", "beginner": "b"}
    scan = wait(client, submit(client, "x = 1\n" * 401).json()["id"])
    assert [f["source"] for f in scan["findings"]] == ["semgrep"]
    assert "400 lines" in scan["ai_note"]


def test_fix_then_accept_creates_a_new_scan(client, ollama):
    fixed = "def average(values):\n    if not values:\n        return 0\n    return sum(values) / len(values)"
    ollama.reply = lambda p: {"bugs": [], "why": "w", "beginner": "b", "replacement": fixed, "imports": [], "rationale": "Checks first.",
                              "tests": "def test_empty():\n    assert average([]) == 0"}
    scan = wait(client, submit(client).json()["id"])
    finding = next(f for f in scan["findings"] if f["rule"] == "division-by-length")
    fix = client.post(f"/api/findings/{finding['id']}/fix").json()
    assert fix["resolved"] is True and fix["new_findings"] == []
    assert fix["code"] == fixed + "\n\naverage([])\n"
    assert "def test_empty" in client.post(f"/api/fixes/{fix['id']}/tests").json()["tests"]
    accepted = client.post(f"/api/fixes/{fix['id']}/accept")
    assert accepted.status_code == 201
    after = wait(client, accepted.json()["id"])
    assert after["score"] > scan["score"] and after["project_id"] == scan["project_id"]


def test_syntax_errors_are_explained_without_the_ai(client, monkeypatch):
    monkeypatch.setattr(config, "OLLAMA_URL", "http://127.0.0.1:9")
    scan = wait(client, submit(client, "def f(x):\n    if x\n        return 1\n").json()["id"])
    [finding] = scan["findings"]
    assert scan["ai_status"] == "done"
    assert "line 2" in finding["why"] and "colon" in finding["beginner"]


def test_fix_adds_a_standard_import_the_model_forgot(ollama):
    ollama.reply = lambda p: {"replacement": 'PASSWORD = os.environ["PASSWORD"]', "imports": [], "rationale": "r"}
    fix = ai.propose_fix("python", 'import json\n\nPASSWORD = "hunter2"\n', Finding("bandit", "r", "t", "low", "security", 3, "m"))
    assert fix.code == 'import os\nimport json\n\nPASSWORD = os.environ["PASSWORD"]\n'


def test_names_that_only_look_like_modules_are_not_imported(ollama):
    ollama.reply = lambda p: {"replacement": "def f(string):\n    return string.strip()", "imports": [], "rationale": "r"}
    fix = ai.propose_fix("python", "def f(string):\n    return string\n", Finding("ai", "r", "t", "low", "bug", 2, "m"))
    assert fix.code == "def f(string):\n    return string.strip()\n"


@pytest.mark.parametrize("line,accepted", [("    if x:", True), ("    if x == 0:", False), ("    if y > 1:", False)])
def test_syntax_fix_may_not_change_the_meaning(ollama, line, accepted):
    code = "def f(x):\n    if x\n        return 1\n"
    ollama.reply = lambda p: {"replacement": f"def f(x):\n{line}\n        return 1", "imports": [], "rationale": "r"}
    finding = Finding("parser", "syntax-error", "Syntax error", "high", "bug", 2, "expected ':'", "if x")
    if accepted:
        assert ai.propose_fix("python", code, finding).code == code.replace("if x", "if x:")
    else:
        with pytest.raises(ai.AiFailed, match="more than the syntax"):
            ai.propose_fix("python", code, finding)


def test_syntax_fix_may_correct_a_misspelt_word(ollama):
    ollama.reply = lambda p: {"replacement": "def f(x):\n    return x", "imports": [], "rationale": "r"}
    finding = Finding("parser", "syntax-error", "Syntax error", "high", "bug", 2, "invalid syntax", "retrun x")
    assert ai.propose_fix("python", "def f(x):\n    retrun x\n", finding).code == "def f(x):\n    return x\n"
