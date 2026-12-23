"""Every call to GitHub, through the authenticated `gh` CLI."""

from __future__ import annotations

import json
import subprocess
from typing import Any


class GhError(RuntimeError):
    """`gh` failed, or GitHub answered with an error."""


def gh(args: list[str], *, check: bool = True) -> tuple[int, str, str]:
    try:
        p = subprocess.run(["gh", *args], capture_output=True, text=True, check=False)
    except FileNotFoundError as e:  # pragma: no cover
        raise GhError("gh CLI not found on PATH") from e
    if check and p.returncode != 0:
        raise GhError(f"gh {' '.join(args[:3])} ... failed: {p.stderr.strip() or p.stdout.strip()}")
    return p.returncode, p.stdout, p.stderr


def graphql(query: str, **variables: str | int | bool | None) -> dict[str, Any]:
    args = ["api", "graphql", "-f", f"query={query}"]
    for name, value in variables.items():
        # -F sends null, booleans and integers with their type; -f always sends a string.
        typed = value is None or isinstance(value, int)
        args += ["-F" if typed else "-f", f"{name}={json.dumps(value) if typed else value}"]
    _, out, _ = gh(args)
    answer: dict[str, Any] = json.loads(out)
    if answer.get("errors"):
        raise GhError("GraphQL errors: " + "; ".join(e.get("message", "?") for e in answer["errors"]))
    data: dict[str, Any] = answer["data"]
    return data


def rest(path: str) -> tuple[bool, Any]:
    """(True, data), or (False, message) when the call failed."""
    code, out, err = gh(["api", "-H", "Accept: application/vnd.github+json", path], check=False)
    if code != 0:
        return False, err.strip() or out.strip()
    try:
        return True, json.loads(out)
    except json.JSONDecodeError:
        return False, out


def current_repo() -> str:
    _, out, _ = gh(["repo", "view", "--json", "nameWithOwner", "-q", ".nameWithOwner"])
    return out.strip()
