"""Reads single files from public GitHub repositories."""

import re
from urllib.parse import quote

import httpx

from .analysis.language import EXTENSIONS
from .config import MAX_BYTES

LINK = re.compile(r"https://github\.com/([\w-]+)/([\w.-]+?)(?:\.git)?(?:/(?:blob|tree)/([\w.-]+)(?:/(.+?))?)?/?")
MAX_FILES = 300


class GithubError(Exception):
    pass


def parse(url: str) -> tuple[str, str, str, str]:
    """(owner, repository, branch, path) from a GitHub link."""
    match = LINK.fullmatch(url.strip())
    parts = [part or "" for part in match.groups()] if match else []
    if not match or any(segment in {".", ".."} for part in parts for segment in part.split("/")):
        raise ValueError("Use a link like https://github.com/owner/repository.")
    owner, repo, branch, path = parts
    return owner, repo, branch or "HEAD", path


def _get(url: str) -> httpx.Response:
    try:
        response = httpx.get(url, timeout=20)
    except httpx.TransportError:
        raise GithubError("GitHub could not be reached. Check the internet connection.") from None
    if response.status_code == 404:
        raise GithubError("Not found. The repository may be private or the link may be wrong.")
    if response.status_code in {403, 429}:
        raise GithubError("GitHub's hourly limit for anonymous requests was reached. Try again later.")
    if response.is_error:
        raise GithubError(f"GitHub answered with error {response.status_code}.")
    return response


def list_files(url: str) -> list[str]:
    owner, repo, branch, path = parse(url)
    tree = _get(f"https://api.github.com/repos/{owner}/{repo}/git/trees/{quote(branch, safe='')}?recursive=1").json()["tree"]
    return [
        entry["path"] for entry in tree
        if entry["type"] == "blob" and 0 < entry["size"] <= MAX_BYTES
        and (entry["path"] == path or entry["path"].startswith(f"{path}/" if path else ""))
        and any(entry["path"].lower().endswith(suffix) for suffix in EXTENSIONS)
    ][:MAX_FILES]


def read_file(url: str, path: str) -> str:
    owner, repo, branch, _ = parse(url)
    if any(segment in {"", ".", ".."} for segment in path.split("/")):
        raise ValueError("That file path is not valid.")
    response = _get(f"https://raw.githubusercontent.com/{owner}/{repo}/{quote(branch, safe='')}/{quote(path)}")
    if len(response.content) > MAX_BYTES:
        raise GithubError("That file is larger than 100 KB.")
    try:
        return response.content.decode()
    except UnicodeDecodeError:
        raise GithubError("That file is not UTF-8 text.") from None
