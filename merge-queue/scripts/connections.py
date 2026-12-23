"""Reading the shapes GitHub's GraphQL API answers with."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any


def nodes(conn: dict[str, Any] | None) -> list[dict[str, Any]]:
    return [n for n in (conn or {}).get("nodes") or [] if n]


def truncated(conn: dict[str, Any] | None) -> bool:
    """True when a connection has more items than we fetched (fail closed)."""
    if not conn or conn.get("totalCount") is None:
        return False
    return bool(conn["totalCount"] > len(conn.get("nodes") or []))


def ts(stamp: str | None) -> datetime:
    if not stamp:
        return datetime.min.replace(tzinfo=timezone.utc)
    return datetime.fromisoformat(stamp.replace("Z", "+00:00"))


def login(actor: dict[str, Any] | None) -> str | None:
    return (actor or {}).get("login")


def is_merge(commit: dict[str, Any]) -> bool:
    return ((commit.get("parents") or {}).get("totalCount") or 1) > 1
