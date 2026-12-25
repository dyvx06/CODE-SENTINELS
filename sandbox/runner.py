"""Runs inside the container: reads code and tests from stdin, prints one JSON result."""

import json
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

seconds = int(sys.argv[1])
work = Path("/tmp/work")
work.mkdir()
given = json.load(sys.stdin)
(work / "solution.py").write_text(given["code"])
(work / "test_solution.py").write_text(given["tests"])


def finish(status, passed=0, failed=0, note=""):
    try:
        output = (work / "output").read_bytes()[-8000:].decode(errors="replace")
    except OSError:
        output = ""
    print(json.dumps({"status": status, "passed": passed, "failed": failed, "output": f"{output}\n{note}".strip()}))
    sys.exit()


command = [sys.executable, "-m", "pytest", "-q", "--tb=short", "-p", "no:cacheprovider", "--junitxml=/tmp/work/result.xml"]
try:
    with open(work / "output", "wb") as output:
        code = subprocess.run(command, cwd=work, stdin=subprocess.DEVNULL, stdout=output, stderr=output, timeout=seconds).returncode
except subprocess.TimeoutExpired:
    finish("timeout", note=f"Stopped after {seconds} seconds.")
if code < 0:
    finish("error", note="The run was stopped, probably because it used more than 256 MB of memory.")
if code == 5:
    finish("error", note="No tests were found. Test names must start with test_.")
try:
    suite = ET.parse(work / "result.xml").getroot().find("testsuite")
    total, bad = int(suite.get("tests")), int(suite.get("failures")) + int(suite.get("errors"))
except (OSError, ET.ParseError):
    finish("error")
finish("passed" if code == 0 else "failed" if code == 1 else "error", total - bad, bad)
