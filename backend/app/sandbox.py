"""Runs submitted code. This is the only module that does, and only inside a container."""

import json
import subprocess
import threading
import uuid
from dataclasses import dataclass

IMAGE = "codesentinel-sandbox"
SECONDS = 10
MAX_OUTPUT = 200_000
LIMITS = ["--network", "none", "--read-only", "--tmpfs", "/tmp:rw,noexec,nosuid,size=32m", "--memory", "256m",
          "--memory-swap", "256m", "--cpus", "1", "--pids-limit", "64", "--cap-drop", "ALL",
          "--security-opt", "no-new-privileges", "--user", "65534:65534"]


class SandboxUnavailable(Exception):
    pass


@dataclass
class TestResult:
    __test__ = False  # not a pytest class
    status: str  # passed, failed, error, timeout
    passed: int
    failed: int
    output: str


def status() -> tuple[bool, str]:
    try:
        done = subprocess.run(["docker", "image", "inspect", IMAGE], capture_output=True, text=True, timeout=10)
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return False, "Docker is not available"
    if done.returncode == 0:
        return True, "Ready"
    return False, "The sandbox image is not built" if "No such image" in done.stderr else "Docker is not running"


def run_tests(code: str, tests: str) -> TestResult:
    ready, note = status()
    if not ready:
        raise SandboxUnavailable(f"{note}, so tests cannot run.")
    name = f"codesentinel-{uuid.uuid4().hex[:12]}"
    process = subprocess.Popen(["docker", "run", "--rm", "-i", "--name", name, *LIMITS, IMAGE, str(SECONDS)],
                               stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)

    def remove():
        subprocess.run(["docker", "rm", "-f", name], capture_output=True)

    # The container stops itself after SECONDS. This is for when it cannot.
    watchdog = threading.Timer(SECONDS + 10, remove)
    watchdog.start()
    try:
        process.stdin.write(json.dumps({"code": code, "tests": tests}).encode())
        process.stdin.close()
        output = process.stdout.read(MAX_OUTPUT)
        if len(output) == MAX_OUTPUT:
            remove()
        process.wait()
    except BrokenPipeError:
        output = b""
        process.wait()
    finally:
        expired = not watchdog.is_alive()
        watchdog.cancel()
    try:
        return TestResult(**json.loads(output))
    except (ValueError, TypeError):
        if expired:
            return TestResult("timeout", 0, 0, f"Stopped after {SECONDS} seconds.")
        return TestResult("error", 0, 0, "The sandbox stopped the run. The code probably used more than 256 MB of memory.")
