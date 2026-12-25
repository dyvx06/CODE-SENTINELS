from dataclasses import dataclass, field

from .complexity import FunctionMetrics, measure
from .language import syntax_error
from .scanners import Finding, scan

PENALTY = {"high": 15, "medium": 7, "low": 2, "info": 0}
COMPLEX = 10


@dataclass
class Analysis:
    findings: list[Finding]
    functions: list[FunctionMetrics] = field(default_factory=list)
    score: int = 0


def analyze(language: str, code: str) -> Analysis:
    if error := syntax_error(language, code):
        line, message = error
        lines = code.splitlines()
        return Analysis([Finding("parser", "syntax-error", "Syntax error", "high", "bug", line,
                                 f"The code cannot run: {message}.", lines[line - 1].strip() if lines else "")])
    findings, functions = scan(language, code), measure(language, code)
    lost = sum(PENALTY[f.severity] for f in findings) + 3 * sum(f.cyclomatic > COMPLEX for f in functions)
    return Analysis(findings, functions, max(0, 100 - lost))
