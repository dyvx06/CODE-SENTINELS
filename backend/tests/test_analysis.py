import pytest

from app.analysis.complexity import measure
from app.analysis.engine import analyze
from app.analysis.language import detect_language, enclosing_block

SLIDE_8 = """def average(values):
    total = sum(values)
    return total / len(values)

average([])
"""

GUARDS = {
    "return": "    if not values:\n        return 0\n",
    "bare return": "    if not values:\n        return\n",
    "raise": "    if not values:\n        raise ValueError('empty')\n",
    "len check": "    if len(values) == 0:\n        return 0\n",
}


def rules(analysis):
    return {f.rule for f in analysis.findings}


def test_slide_8_bug_is_found():
    [finding] = [f for f in analyze("python", SLIDE_8).findings if f.category == "bug"]
    assert (finding.line, finding.title) == (3, "Possible division by zero")
    assert finding.evidence == "return total / len(values)"
    assert finding.cwe == 369


@pytest.mark.parametrize("guard", GUARDS.values(), ids=GUARDS.keys())
def test_guarded_division_is_not_reported(guard):
    code = f"def average(values):\n{guard}    return sum(values) / len(values)\n"
    assert "division-by-length" not in rules(analyze("python", code))


def test_same_weakness_from_two_tools_is_one_finding():
    code = "import subprocess\n\n\ndef run(cmd):\n    return subprocess.call(cmd, shell=True)\n"
    [finding] = [f for f in analyze("python", code).findings if f.cwe == 78]
    assert finding.source == "bandit, semgrep"
    assert finding.severity == "high"
    assert finding.category == "security"


@pytest.mark.parametrize("language,code", [
    ("python", 'PASSWORD = "hunter2-prod"\n'),
    ("python", 'API_KEY = "sk-live-123456"\n'),
    ("javascript", 'const password = "hunter2-prod";\n'),
])
def test_hardcoded_secret(language, code):
    findings = analyze(language, code).findings
    assert [(f.line, f.category) for f in findings] == [(1, "security")]


def test_undefined_name():
    [finding] = analyze("python", "print(missing)\n").findings
    assert (finding.rule, finding.severity, finding.category) == ("undefined-variable", "high", "bug")


@pytest.mark.parametrize("language,code,line", [
    ("python", "x = 1\ndef f(:\n    pass\n", 2),
    ("javascript", "let x = 1;\nfunction f( {\n", 2),
])
def test_syntax_error_is_a_finding(language, code, line):
    result = analyze(language, code)
    [finding] = result.findings
    assert (finding.source, finding.line, finding.severity) == ("parser", line, "high")
    assert result.score == 0


def test_score_is_repeatable_and_drops_with_findings():
    clean = analyze("python", "def add(a, b):\n    return a + b\n")
    assert clean.score == 100
    assert analyze("python", SLIDE_8).score == analyze("python", SLIDE_8).score < 100


@pytest.mark.parametrize("code,time", [
    ("def f(a):\n    if a:\n        return 1\n    return 2\n", "O(1)"),
    ("def f(a):\n    return sum(a) / len(a)\n", "O(n)"),
    ("def f(a):\n    for x in a:\n        for y in a:\n            print(x, y)\n", "O(n^2)"),
    ("def f():\n    for x in range(10):\n        print(x)\n", "O(1)"),
    ("def f(a):\n    return sorted(a)\n", "O(n log n)"),
    ("def f(a, t):\n    lo, hi = 0, len(a)\n    while lo < hi:\n        m = (lo + hi) // 2\n        if a[m] < t:\n            lo = m + 1\n        else:\n            hi = m\n    return lo\n", "O(log n)"),
    ("def f(n):\n    if n < 2:\n        return n\n    return f(n - 1) + f(n - 2)\n", "O(2^n)"),
    ("def f(n):\n    if n < 2:\n        return 1\n    return n * f(n - 1)\n", "O(n)"),
    ("def f(t):\n    if t is None:\n        return 0\n    return 1 + max(f(t.left), f(t.right))\n", "O(n)"),
    ("def f(a):\n    if len(a) < 2:\n        return a\n    m = len(a) // 2\n    left = f(a[:m])\n    right = f(a[m:])\n    out = []\n    while left and right:\n        out.append(left.pop())\n    return out\n", "O(n log n)"),
])
def test_time_estimate_python(code, time):
    [metrics] = measure("python", code)
    assert metrics.time == time


def test_metrics_javascript():
    code = "function f(a) {\n  for (const x of a) {\n    a.forEach(y => { if (x && y) console.log(x); });\n  }\n}\n"
    metrics = next(m for m in measure("javascript", code) if m.name == "f")
    assert (metrics.time, metrics.loop_depth, metrics.lines) == ("O(n^2)", 2, 5)


def test_space_estimate():
    build = "def f(a):\n    out = []\n    for x in a:\n        out.append(x)\n    return out\n"
    assert measure("python", build)[0].space == "O(n)"
    assert measure("python", "def f(a):\n    return sum(a)\n")[0].space == "O(1)"


@pytest.mark.parametrize("filename,code,expected", [
    ("a.py", "x = 1", "python"),
    ("a.js", "let x = 1", "javascript"),
    ("a.java", "class A {}", None),
    ("", SLIDE_8, "python"),
    ("", "function f(a) { return a.length; }", "javascript"),
])
def test_detect_language(filename, code, expected):
    assert detect_language(filename, code) == expected


def test_enclosing_block():
    code = "import os\n\n\nclass A:\n    x = 1\n\n    @property\n    def b(self):\n        def c():\n            return 1\n        return c()\n"
    assert enclosing_block("python", code, 10) == (7, 11)
    assert enclosing_block("python", code, 1) == (1, 1)
    assert enclosing_block("python", code, 5) == (5, 5)
    assert enclosing_block("python", SLIDE_8, 3) == (1, 3)


@pytest.mark.parametrize("code,rule", [
    ("function f(a) {\n  for (let i = 0; i <= a.length; i++) { use(a[i]); }\n}\n", "js-index-past-end"),
    ("function f(a) { return total(a) / a.length; }\n", "js-division-by-length"),
    ("if (x === NaN) { go(); }\n", "js-compare-nan"),
    ("if (x == 1) { go(); }\n", "js-loose-equality"),
    ("try { go(); } catch (e) { }\n", "js-empty-catch"),
    ("el.innerHTML = name;\n", "js-inner-html"),
    ("eval(text);\n", "js-eval"),
])
def test_javascript_rules(code, rule):
    assert rule in rules(analyze("javascript", code))


def test_javascript_guarded_division_is_not_reported():
    code = "function f(a) {\n  if (a.length === 0) return 0;\n  return total(a) / a.length;\n}\n"
    assert "js-division-by-length" not in rules(analyze("javascript", code))


def test_python_index_past_end():
    code = "def f(a, best):\n    for i in range(len(a) + 1):\n        if a[i] > best:\n            best = a[i]\n    return best\n"
    assert [f.line for f in analyze("python", code).findings if f.rule == "index-past-end"] == [2]
    prefixes = "def f(a):\n    for i in range(len(a) + 1):\n        print(a[:i])\n"
    assert "index-past-end" not in rules(analyze("python", prefixes))


def test_safe_subprocess_call_is_not_reported():
    assert analyze("python", 'import subprocess\n\nsubprocess.call(["tar", "czf", "backup.tgz", "data"])\n').findings == []
