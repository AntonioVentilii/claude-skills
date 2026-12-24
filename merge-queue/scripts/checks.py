"""The CI state of a pull request's head commit."""

from __future__ import annotations

from typing import Any

from connections import nodes, truncated

CHECK_OK = {"SUCCESS", "NEUTRAL", "SKIPPED"}
WAITING = {"PENDING", "EXPECTED"}


def _name(check: dict[str, Any]) -> str:
    return check.get("name") or check.get("context") or "?"


def _outcome(check: dict[str, Any]) -> str:
    if check.get("__typename") == "CheckRun":
        if check.get("status") != "COMPLETED":
            return "pending"
        return "passed" if check.get("conclusion") in CHECK_OK else "failing"
    if check.get("state") in WAITING:
        return "pending"
    return "passed" if check.get("state") == "SUCCESS" else "failing"


def _beyond_the_page(rollup: dict[str, Any], found: dict[str, list[str]]) -> None:
    """GitHub's aggregate state covers every context, including any beyond the
    page we fetched, or of the same name as a later one (two workflows may both
    have a `test`): never report better than it."""
    total = rollup.get("state")
    if total in ("FAILURE", "ERROR") and not found["failing"]:
        hidden = sorted({_name(c) for c in nodes(rollup.get("contexts")) if _outcome(c) == "failing"})
        found["failing"] += hidden or [f"(aggregate state {total}; failing check not in fetched page)"]
    if found["failing"] or found["pending"]:
        return
    if total in WAITING:
        found["pending"].append(f"(aggregate state {total})")
    elif truncated(rollup.get("contexts")) and total != "SUCCESS":
        found["pending"].append("(more than 100 checks; aggregate state not SUCCESS)")


def checks_summary(pr: dict[str, Any], required: list[str] | None = None) -> dict[str, Any]:
    commits = nodes(pr.get("commits"))
    commit = commits[-1]["commit"] if commits else {}
    rollup = commit.get("statusCheckRollup") or {}
    # A re-run leaves the old CheckRun in the rollup; keep the latest per name
    # by giving later entries priority (GraphQL returns them in creation order).
    latest = {_name(c): c for c in nodes(rollup.get("contexts"))}
    found: dict[str, list[str]] = {"failing": [], "pending": [], "passed": []}
    for name, check in latest.items():
        found[_outcome(check)].append(name)
    _beyond_the_page(rollup, found)
    found["pending"] += [f"{r} (required, not reported yet)" for r in required or [] if r not in latest]
    if commit.get("oid") != pr.get("headRefOid"):
        # Right after a push GitHub may still answer with the previous commit.
        found = {"failing": [], "pending": ["(the checks read are not of the head commit yet)"], "passed": []}
    states = {"failing": "failure", "pending": "pending", "passed": "success"}
    return {
        "state": next((state for kind, state in states.items() if found[kind]), "none"),
        "failing": found["failing"],
        "pending": found["pending"],
        "passed": len(found["passed"]),
        "sha": commit.get("oid"),
        "required": required or [],
    }
