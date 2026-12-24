"""Every call to GitHub, through the authenticated `gh` CLI."""

from __future__ import annotations

import json
import subprocess
from typing import Any

# How GitHub refuses, with a 403, what the repository's plan doesn't include.
NOT_ON_THIS_PLAN = "Upgrade to"


class GhError(RuntimeError):
    """`gh` failed, or GitHub answered with an error."""


def gh(args: list[str], *, check: bool = True) -> tuple[int, str, str]:
    try:
        p = subprocess.run(["gh", *args], capture_output=True, text=True, check=False)
    except FileNotFoundError as e:
        raise GhError("gh CLI not found on PATH") from e
    if check and p.returncode != 0:
        raise GhError(f"gh {' '.join(args[:3])} ... failed: {p.stderr.strip() or p.stdout.strip()}")
    return p.returncode, p.stdout, p.stderr


def graphql(query: str, repo: str, **variables: str | int | bool | None) -> dict[str, Any]:
    """`query` takes $owner and $name, which come from `repo`."""
    owner, name = repo.split("/", 1)
    args = ["api", "graphql", "-f", f"query={query}", "-f", f"owner={owner}", "-f", f"name={name}"]
    for key, value in variables.items():
        # -F sends null, booleans and integers with their type; -f always sends a string.
        typed = value is None or isinstance(value, int)
        args += ["-F" if typed else "-f", f"{key}={json.dumps(value) if typed else value}"]
    _, out, _ = gh(args)
    try:
        answer: dict[str, Any] = json.loads(out)
    except json.JSONDecodeError as e:
        raise GhError(f"GraphQL answered with something that is not JSON: {out.strip()[:160]}") from e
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


def absent(message: str) -> bool:
    """Whether a failed `rest` call says that the thing doesn't exist, or isn't
    available on this plan. Anything else (an outage, a rate limit, a token that
    can't see it) says nothing about it, and must not be read as "there is none"."""
    return "(HTTP 404)" in message or (NOT_ON_THIS_PLAN in message and "(HTTP 403)" in message)


def refused(message: str) -> bool:
    """Whether a failed `rest` call says that this user may not see the thing.
    A rate limit is a 403 too, and says nothing about the user."""
    return "(HTTP 403)" in message and "rate limit" not in message.lower()


def current_repo() -> str:
    _, out, _ = gh(["repo", "view", "--json", "nameWithOwner", "-q", ".nameWithOwner"])
    return out.strip()
