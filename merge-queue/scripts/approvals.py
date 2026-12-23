"""The approvals gate: what GitHub's rules ask, and what reviewers said."""

from __future__ import annotations

from typing import Any

from connections import login, nodes, ts
from copilot import is_copilot

OPINIONS = ("APPROVED", "CHANGES_REQUESTED", "DISMISSED")


def _opinions(pr: dict[str, Any]) -> dict[str, str]:
    """The latest opinion of each person."""
    reviews = sorted(nodes(pr.get("reviews")), key=lambda r: ts(r.get("submittedAt")))
    return {
        login(r.get("author")) or "?": r["state"]
        for r in reviews
        if not is_copilot(r.get("author")) and r.get("state") in OPINIONS
    }


def _names(people: list[str]) -> str:
    return ", ".join("@" + p for p in people)


def _missing(rules: dict[str, Any], approvers: list[str]) -> str:
    need = rules.get("required_approvals", 0)
    bits = [f"requires {need} approving review(s)" if need else "requires approving review(s)", f"has {len(approvers)}"]
    if rules.get("code_owner_review"):
        bits.append("code-owner review required")
    return ", ".join(bits) + " (you cannot approve your own PR)"


def _not_required(rules: dict[str, Any], approvers: list[str]) -> str:
    detail = "GitHub requires no approval for this PR"
    if rules.get("code_owner_review"):
        detail += (
            " (the code-owner rule exists but GitHub doesn't apply it here:"
            " no CODEOWNERS file, or you own the files changed)"
        )
    return detail + (f"; {len(approvers)} approval(s) anyway" if approvers else "")


def eval_approvals(pr: dict[str, Any], rules: dict[str, Any]) -> dict[str, Any]:
    opinions = _opinions(pr)
    approvers = sorted(who for who, state in opinions.items() if state == "APPROVED")
    against = sorted(who for who, state in opinions.items() if state == "CHANGES_REQUESTED")
    decision = pr.get("reviewDecision")
    if against:
        enforced = "" if decision == "CHANGES_REQUESTED" else " (not enforced by rules, still outstanding)"
        return {"ok": False, "detail": f"changes requested by {_names(against)}{enforced}"}
    if decision == "CHANGES_REQUESTED":
        return {"ok": False, "detail": "GitHub reports changes requested (reviewer not in the fetched reviews)"}
    if decision == "REVIEW_REQUIRED":
        return {"ok": False, "detail": _missing(rules, approvers)}
    if decision == "APPROVED":
        return {"ok": True, "detail": f"approved by {_names(approvers)}" if approvers else "approved"}
    return {"ok": True, "detail": _not_required(rules, approvers)}
