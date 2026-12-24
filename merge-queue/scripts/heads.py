"""Did a pull request's head move, and is what arrived something the user approved."""

from __future__ import annotations

import re
from collections.abc import Callable
from typing import Any

from commits import MergeChecker
from connections import login

MERGE_OF_BASE = r"^Merge (remote-tracking )?branch '(origin/)?{base}'"
SHORT_SHA = 7
SHOWN_COMMITS = 3


def _short(sha: str | None) -> str:
    return (sha or "")[:SHORT_SHA]


def diff_heads(before: dict[int, str], now: list[dict[str, Any]]) -> dict[str, Any]:
    """What changed among open PRs since the briefing: `before` = number→head
    from the briefing (all PRs it saw, queued or not); `now` = open PRs."""
    current = {n["number"]: n for n in now}
    return {
        "changed": [
            {
                "number": k,
                "title": current[k].get("title"),
                "was": _short(v),
                "now": _short(current[k].get("headRefOid")),
            }
            for k, v in sorted(before.items())
            if k in current and not (current[k].get("headRefOid") or "").startswith(v)
        ],
        "appeared": [
            {"number": k, "title": n.get("title"), "author": login(n.get("author")), "base": n.get("baseRefName")}
            for k, n in sorted(current.items())
            if k not in before
        ],
        "closed_or_merged": sorted(k for k in before if k not in current),
    }


def _headline(commit: dict[str, Any]) -> str:
    message = (commit.get("commit") or {}).get("message") or ""
    return message.splitlines()[0] if message else ""


def _merges_base(commit: dict[str, Any], base: str, in_base: Callable[[str], bool] | None) -> bool:
    """A merge commit one of whose other parents is in the base's history.
    Decided from the parents (in_base), whatever the message says; the standard
    git message is only the fallback without a lookup."""
    others = [p.get("sha") for p in (commit.get("parents") or [])][1:]
    if not others:
        return False
    if in_base:
        return any(in_base(p) for p in others if p)
    return bool(re.match(MERGE_OF_BASE.format(base=re.escape(base)), _headline(commit)))


def _by_hand(commit: dict[str, Any], how: str | None) -> str | None:
    """How a merge of the base differs from what git would do by itself, if it does."""
    changes = {"resolved": "conflicts resolved by hand", "edited": "extra changes"}.get(how or "")
    name = _headline(commit) or _short(commit.get("sha", "?"))
    return f"{name} (merge of the base with {changes})" if changes else None


def classify_head_change(
    compare: dict[str, Any],
    base: str,
    in_base: Callable[[str], bool] | None = None,
    merge_checker: MergeChecker | None = None,
) -> dict[str, Any]:
    """compare = REST compare <approved head>...<current head>. Returns
    {"kind": "rewritten"} (force-push: the approved head isn't an ancestor),
    {"kind": "merges_only", "count": n} (only merges of the base were added,
    e.g. someone pressed Update branch), {"kind": "new_commits", "commits":
    [headline, ...]} (new work nobody approved), or {"kind": "unverified",
    "error": why} (more commits than GitHub lists)."""
    if compare.get("status") not in ("ahead", "identical"):
        return {"kind": "rewritten", "status": compare.get("status")}
    listed = compare.get("commits") or []
    if compare.get("total_commits", 0) > len(listed):
        error = f"GitHub lists only {len(listed)} of its {compare['total_commits']} commits"
        return {"kind": "unverified", "error": error}
    new: list[str] = []
    merges, unchecked = 0, 0
    for c in listed:
        # The compare lists every commit reachable from the new head but not
        # from the approved one, so a merge of the base brings the base's own
        # commits along: those are already in the base, not new work.
        if in_base and c.get("sha") and in_base(c["sha"]):
            continue
        if not _merges_base(c, base, in_base):
            new.append(_headline(c) or _short(c.get("sha", "?")))
            continue
        how = merge_checker(c.get("sha"), [p.get("sha") for p in c["parents"]]) if merge_checker else "clean"
        edited = _by_hand(c, how)
        if edited:
            new.append(edited)
            continue
        merges += 1
        unchecked += how is None
    if new:
        return {"kind": "new_commits", "commits": new}
    out: dict[str, Any] = {"kind": "merges_only", "count": merges}
    if unchecked:
        out["unchecked_merges"] = unchecked
    return out


def _not_approved(approved: str, current: str, change: dict[str, Any]) -> str:
    if change["kind"] == "unverified":
        return (
            f"can't verify the head against the briefing (comparing {approved}...{current}"
            f" failed: {change.get('error', '?')})"
        )
    if change["kind"] == "rewritten":
        return f"branch rewritten since the briefing (was {approved}, now {change.get('status') or 'diverged'})"
    commits = change["commits"]
    more = "…" if len(commits) > SHOWN_COMMITS else ""
    return f"{len(commits)} new commit(s) pushed since the briefing: " + "; ".join(commits[:SHOWN_COMMITS]) + more


def apply_head_change(r: dict[str, Any], approved: str, change: dict[str, Any]) -> None:
    """Approved-head check (only PRs the user approved in the briefing)."""
    r["head_changed"] = {"approved": approved, **change}
    was, now = _short(approved), _short(r["head_sha"])
    if change["kind"] != "merges_only":
        why = _not_approved(was, now, change)
        r["blockers"].append(f"{why} - not what you approved; re-run the queue to review it")
        r["next"] = "skip"
        return
    unchecked = change.get("unchecked_merges")
    doubt = f"; {unchecked} couldn't be checked locally for hand-resolved conflicts" if unchecked else ""
    r["warnings"].append(
        f"someone else pushed to it during the run ({was} → {now}):"
        f" only {change['count']} clean merge(s) of the base, OK{doubt}"
    )
