import subprocess

import pytest

from app.sandbox import run_tests

SLIDE_8 = "def average(values):\n    total = sum(values)\n    return total / len(values)\n"


def test_counts_passes_and_failures():
    tests = "from solution import average\n\ndef test_a():\n    assert average([1, 3]) == 2\n\ndef test_b():\n    assert average([]) == 0\n"
    result = run_tests(SLIDE_8, tests)
    assert (result.status, result.passed, result.failed) == ("failed", 1, 1)
    assert "ZeroDivisionError" in result.output
    fixed = SLIDE_8.replace("    total", "    if not values:\n        return 0\n    total")
    result = run_tests(fixed, tests)
    assert (result.status, result.passed, result.failed) == ("passed", 2, 0)


def test_code_that_crashes_on_import():
    result = run_tests(SLIDE_8 + "\naverage([])\n", "from solution import average\n\ndef test_a():\n    assert average([1]) == 1\n")
    assert result.status == "error"
    assert "ZeroDivisionError" in result.output


def test_no_tests():
    result = run_tests("x = 1\n", "x = 1\n")
    assert result.status == "error" and "No tests" in result.output


def run_body(body, setup=""):
    return run_tests("", f"import os, socket, subprocess, sys\n{setup}\ndef test_it():\n" + "".join(f"    {l}\n" for l in body.splitlines()))


def test_infinite_loop_is_stopped():
    assert run_body("while True:\n    pass").status == "timeout"


def test_endless_output_is_contained():
    result = run_body("while True:\n    os.write(1, b'x' * 65536)")
    assert result.status in {"failed", "error", "timeout"} and len(result.output) < 10_000


def test_memory_is_limited():
    assert run_body("x = bytearray(1024 ** 3)\nassert len(x)").status in {"failed", "error"}


def test_process_flood_is_contained():
    result = run_body("while True:\n    subprocess.Popen(['sleep', '60'])")
    assert result.status in {"failed", "error", "timeout"}


@pytest.mark.parametrize("body,error", [
    ("socket.create_connection(('1.1.1.1', 53), timeout=3)", "unreachable"),
    ("open('/runner.py', 'a')", "Read-only file system|Permission denied"),
    ("open('/etc/new', 'w')", "Read-only file system|Permission denied"),
    ("os.setuid(0)", "Operation not permitted"),
])
def test_blocked_actions(body, error):
    result = run_body(body)
    assert result.status == "failed"
    assert any(e in result.output for e in error.split("|"))


def test_nothing_from_this_computer_is_visible():
    assert run_body("assert not os.path.exists('/Users')\nassert os.getuid() == 65534").status == "passed"


def test_no_container_is_left_behind():
    run_body("while True:\n    subprocess.Popen(['sleep', '60'])")
    names = subprocess.run(["docker", "ps", "-a", "--filter", "name=codesentinel-", "--format", "{{.Names}} {{.Status}}"],
                           capture_output=True, text=True).stdout
    assert "Exited" not in names
