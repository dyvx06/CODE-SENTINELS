import re
from pathlib import Path

from jinja2 import Environment, FileSystemLoader
from markupsafe import Markup, escape

from .analysis.scanners import SEVERITIES
from .db import Scan

templates = Environment(loader=FileSystemLoader(Path(__file__).parent / "templates"), autoescape=True,
                        trim_blocks=True, lstrip_blocks=True)
# Text in which `backticks` mark code. It is escaped first.
templates.filters["prose"] = lambda text: Markup(re.sub(r"`([^`\n]+)`", r"<code>\1</code>", str(escape(text))))


def render(scan: Scan) -> str:
    findings = sorted(scan.findings, key=lambda f: (SEVERITIES.index(f.severity), f.line))
    counts = {s: sum(f.severity == s for f in findings) for s in SEVERITIES[:3]}
    return templates.get_template("report.html").render(scan=scan, findings=findings, counts=counts)
