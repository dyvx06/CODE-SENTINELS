# CodeSentinel AI: design

2026-12-24. Source: `CodeSentinel_AI_Final_Year_Project.pptx` (12 slides).

## Intent

A web app that takes source code, finds problems, explains them in plain language, suggests a
fix, and tests that fix in isolation before the user accepts it. It is assumed to be for a
final-year demo and viva, so a complete, reliable workflow matters more than many languages.

## Goals

- Every step on slide 3 works: submit, analyze, explain, improve, validate.
- Slide 8's example (`average([])`) is detected, explained, fixed and tested end to end.
- Submitted code never leaves the machine.
- Scanning still works when the AI model or Docker is unavailable, and the app says what is off.

## Non-goals

Online deployment, private repositories, whole-repository scans, languages beyond Python and
JavaScript, running JavaScript tests.

## What would make it a failure

- Presenting an AI guess as a fact, or a fix as "validated" when no test ran.
- Running submitted code anywhere except inside the sandbox.

## Approaches considered

| Choice | Options | Picked |
|---|---|---|
| AI service | Claude API: stronger, paid, code leaves the computer. Ollama: free, private, weaker | **Ollama** (user's choice) |
| Model size | 14-19 GB coding models need more memory than most student computers have. 4.7 GB leaves less for Docker. A 4B model (up to 4.0 GB) fits | **`qwen3.5:4b`**, changeable with one setting |
| Finding bugs like slide 8 | AI only: a small model can miss it. Own scanner rules as well: repeatable | **Both** |
| Fixing | Rewrite the whole file: slow, and small models drop code. Rewrite only the affected function | **Affected function** |
| Database | A PostgreSQL server installed on the computer: one more thing to set up. PostgreSQL in Docker | **In Docker**, so Docker Desktop is the only thing to install |

## How it works

**Submit.** Paste code, upload a file, or give a public GitHub link and pick one file. One scan
is one file, up to 100 KB. Scans belong to a project; projects belong to a user.

**Analyze.** Tree-sitter identifies the language and any syntax error. Then:

- Python: Pylint, Bandit, Semgrep. JavaScript: Semgrep.
- Semgrep uses our own rules (kept in the project, work offline) plus its public rule packs,
  downloaded once at setup.
- Findings on the same line with the same weakness number (CWE) are merged.
- Per function: cyclomatic complexity, loop depth, and estimated time and space complexity,
  always labelled as estimates.
- Quality score: 100, minus 15 / 7 / 2 for each high / medium / low scanner finding, minus 3 for
  each function with complexity above 10, never below 0. Code that does not parse scores 0. AI findings do not count, so the same
  code always gets the same score.

**Explain.** Scanner results appear first. The AI then runs in the background: it looks for bugs
the scanners missed, and explains each finding in a standard and a beginner version. An AI
finding must quote a line that exists in the file, and must survive a second look in which the model
traces the code with the claimed input. Otherwise it is dropped. AI findings are labelled.
Files over 400 lines skip the AI bug search, and the report says so. Syntax errors get a fixed
explanation, because the small model explained them wrongly in every sample tried.

**Improve.** "Suggest a fix" sends the affected function to the AI and puts the result back in
the file. The fix is rejected if the file no longer parses. The scanners run again on the fixed
file to show whether the finding is gone and whether anything new appeared.

**Validate (Python).** The AI drafts tests; the user edits and approves them. Original and fixed
code both run against them. Each run is a throwaway Docker container: no network, no host
folders, read-only system, non-root user, 256 MB of memory, 1 CPU, 64 processes, 10 seconds.
Accepting a fix creates a new scan, so the project's history shows the change.

**Report and history.** A dashboard lists projects, scans and quality over time. Each scan
downloads as a self-contained HTML report.

## Parts

React + Monaco (bundled, no CDN) → FastAPI → analysis, AI and sandbox modules → PostgreSQL.
FastAPI also serves the built web page, so there is one address: `http://localhost:8000`.

The deck lists file/object storage. Files are at most 100 KB, so they are stored in PostgreSQL.

## Limits to state in the viva

- A 4B model gives wrong explanations and fixes more often than a large one. That is why fixes are
  re-scanned and tested.
- Passing AI-drafted tests shows the fix meets those tests, not that it is correct.
- Slide 8 returns 0 for an empty list. That is a design decision, not the only correct fix.
