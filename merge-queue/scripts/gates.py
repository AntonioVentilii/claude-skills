"""Every gate for one pull request, in order, and what to do with it next."""

from __future__ import annotations

import fnmatch
import re
from collections.abc import Iterator
from typing import Any

from approvals import eval_approvals
from checks import checks_summary
from connections import is_merge, login, nodes, truncated
from copilot import eval_copilot, is_copilot

# What a PR that can still be merged by this run has as `next`.
ACTIONABLE = ("merge", "wait_checks", "update", "confirm")


def _labels(pr: dict[str, Any]) -> set[str]:
    return {label["name"].lower() for label in nodes(pr.get("labels"))}


def is_release_pr(pr: dict[str, Any], cfg: dict[str, Any]) -> str | None:
    release = cfg.get("release", {})
    head, title = pr.get("headRefName") or "", pr.get("title") or ""
    if any(fnmatch.fnmatch(head, pattern) for pattern in release.get("branches", [])):
        return f"release branch `{head}`"
    label = next((name for name in release.get("labels", []) if name.lower() in _labels(pr)), None)
    if label:
        return f"release label `{label}`"
    if any(re.search(pattern, title, re.I) for pattern in release.get("titles", [])):
        return "release title"
    return None


def rebase_risk(pr: dict[str, Any]) -> dict[str, Any] | None:
    """Predict a server-side rebase conflict. A PR's commit list only holds
    commits that aren't in the base yet; if some of them belong to ANOTHER,
    already merged PR, that PR was squash- or rebase-merged, so its changes
    are in the base under different commits and replaying them conflicts.
    Merge commits in the PR are another usual cause."""
    commits = [n.get("commit") or {} for n in nodes(pr.get("prCommits"))]
    owners = [c.get("associatedPullRequests") for c in commits]
    unknown = truncated(pr.get("prCommits")) or any(truncated(o) for o in owners)
    merges = sum(is_merge(c) for c in commits)
    others = {o["number"] for conn in owners for o in nodes(conn) if o.get("merged")} - {pr.get("number")}
    bits = []
    if unknown:
        bits.append("too many commits (or PRs per commit) to check them all: a conflict can't be ruled out")
    if others:
        refs = ", ".join(f"#{n}" for n in sorted(others))
        bits.append(f"carries the original commits of {refs}, already merged into the base as different commits")
    if merges:
        bits.append(f"contains {merges} merge commit(s)")
    if not bits:
        return None
    return {"merged_prs": sorted(others), "merge_commits": merges, "unknown": unknown, "reason": "; ".join(bits)}


def _merged_text(pr: dict[str, Any]) -> str:
    by, at = login(pr.get("mergedBy")), pr.get("mergedAt")
    return "already merged" + (f" by @{by}" if by else "") + (f" at {at}" if at else "")


def _filtered_author(author: str, ctx: dict[str, Any]) -> str | None:
    wanted = ctx["cfg"].get("author", "me")
    if ctx.get("explicit"):
        return None
    if wanted == "me" and author.lower() != ctx["viewer"].lower():
        return f"author @{author} (filter: mine)"
    if isinstance(wanted, list) and author.lower() not in {w.lower() for w in wanted}:
        return f"author @{author} not in filter"
    return None


def _excluded(pr: dict[str, Any], author: str, ctx: dict[str, Any]) -> str | None:
    """Why the PR is not part of this queue at all, if it isn't."""
    if pr.get("merged"):
        return _merged_text(pr)
    if pr.get("state") not in (None, "OPEN"):
        return f"not open ({pr.get('state')})"
    release = is_release_pr(pr, ctx["cfg"])
    if release:
        return f"release PR ({release})"
    filtered = _filtered_author(author, ctx)
    if not filtered and pr.get("baseRefName") != ctx["base"]:
        return f"targets `{pr.get('baseRefName')}`, not the default branch `{ctx['base']}`"
    return filtered


def _held(pr: dict[str, Any], cfg: dict[str, Any]) -> Iterator[str]:
    if truncated(pr.get("labels")):
        yield "more than 100 labels: cannot check hold labels safely, check manually"
    if truncated(pr.get("reviewThreads")):
        yield "more than 100 review threads: cannot check them safely, check manually"
    hold = sorted(_labels(pr) & {x.lower() for x in cfg.get("exclude_labels", [])})
    if hold:
        yield "hold label: " + ", ".join(hold)
    if any(re.search(pattern, pr.get("title") or "", re.I) for pattern in cfg.get("exclude_title_patterns", [])):
        yield "title marks it WIP / do-not-merge"
    if pr.get("isDraft"):
        yield "draft (not ready for review)"


def _copilot(pr: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any]:
    gate = eval_copilot(
        pr,
        ctx["cfg"],
        repo_uses=ctx["repo_uses_copilot"],
        confirmed=ctx.get("confirmed", {}).get(pr["number"]),
        merge_checker=ctx.get("merge_checker"),
    )
    if gate["status"] == "missing" and ctx["rules"].get("copilot_review") and "opened against" not in gate["detail"]:
        gate["detail"] = gate["detail"].replace(
            "(repo normally gets one)",
            "(a branch rule should have requested it, but it never started on this PR: e.g. it was opened as a"
            " draft, or before the rule existed)",
        )
    return gate


def _unseen_by_copilot(after_review: dict[str, Any]) -> Iterator[str]:
    own = (after_review.get("commits") or 0) - (after_review.get("merges") or 0)
    if own > 0:
        yield f"{own} new commit(s) since the Copilot review: code Copilot hasn't seen"
    if after_review.get("hand_merges"):
        yield (
            f"{after_review['hand_merges']} merge(s) of the base with conflicts resolved by hand since the Copilot"
            " review: code Copilot hasn't seen"
        )


def _open_conversations(pr: dict[str, Any]) -> str | None:
    """Unresolved threads that Copilot did not start: its own are its gate's."""
    first = [
        next(iter(nodes(t.get("comments"))), None) for t in nodes(pr.get("reviewThreads")) if not t.get("isResolved")
    ]
    count = sum(c is not None and not is_copilot(c.get("author")) for c in first)
    return f"{count} unresolved non-Copilot review thread(s)" if count else None


def _conflict(mergeable: str | None) -> str | None:
    if mergeable == "MERGEABLE":
        return None
    if mergeable == "CONFLICTING":
        return "merge conflicts with base - needs manual resolution"
    return f"mergeability is {mergeable or 'unknown'} (GitHub still computing it) - re-run shortly"


def _locked_fork(pr: dict[str, Any]) -> bool:
    return bool(pr.get("isCrossRepository")) and not pr.get("maintainerCanModify")


def _run_gates(pr: dict[str, Any], ctx: dict[str, Any], res: dict[str, Any]) -> None:
    """Fill the gates, the blockers and the warnings, in the order they are explained."""
    cfg, rules, gates = ctx["cfg"], ctx["rules"], res["gates"]
    blockers, warnings = res["blockers"], res["warnings"]
    blockers += _held(pr, cfg)
    if truncated(pr.get("reviews")):
        warnings.append("more than 100 reviews: only the latest 100 were read (GitHub's review decision still applies)")
    gates["ready"] = {"ok": not pr.get("isDraft"), "detail": "draft" if pr.get("isDraft") else "ready for review"}
    gates["copilot"] = copilot = _copilot(pr, ctx)
    if copilot["status"] in ("pending", "missing", "unhandled"):
        blockers.append("Copilot: " + copilot["detail"])
    warnings += _unseen_by_copilot(copilot.get("after_review") or {})
    gates["approvals"] = approvals = eval_approvals(pr, rules)
    if not approvals["ok"]:
        blockers.append("approvals: " + approvals["detail"])
    talk = _open_conversations(pr)
    if talk and rules.get("thread_resolution"):
        blockers.append(f"{talk} (conversation resolution required)")
    elif talk:
        warnings.append(talk)
    gates["mergeable"] = {"ok": pr.get("mergeable") == "MERGEABLE", "detail": pr.get("mergeable")}
    conflict = _conflict(pr.get("mergeable"))
    if conflict:
        blockers.append(conflict)
    if _locked_fork(pr) and cfg.get("update") != "none":
        warnings.append("fork PR without maintainer edits: cannot update branch")
    # Informational now: CI is read again after the update.
    gates["checks"] = checks_summary(pr, rules.get("required_checks"))
    if pr.get("autoMergeRequest"):
        warnings.append(f"auto-merge already enabled ({pr['autoMergeRequest'].get('mergeMethod') or '?'})")
    gates["up_to_date"] = {"behind_by": ctx.get("behind", {}).get(pr["number"])}


def _avoid_failing_rebase(pr: dict[str, Any], ctx: dict[str, Any], res: dict[str, Any], *, needs_update: bool) -> None:
    risk = rebase_risk(pr) if res["update_method"] == "rebase" else None
    if not risk:
        return
    res["rebase_risk"] = risk
    if ctx["cfg"].get("rebase_fallback", "merge") == "merge" and ctx.get("merge_method", "squash") == "squash":
        res["update_method"] = "merge"
        res["warnings"].append("rebase would conflict (see below): will merge the base in instead")
    elif needs_update:
        res["blockers"].append(
            f"rebase would conflict: {risk['reason']}"
            " (fix the branch, or allow `rebase_fallback: merge` with squash merges)"
        )
    else:
        res["warnings"].append(f"a rebase would conflict if the base moves: {risk['reason']}")


def _block_on_update(pr: dict[str, Any], ctx: dict[str, Any], res: dict[str, Any]) -> bool:
    """Whether the PR must be updated first; adds a blocker when it can't be."""
    cfg, base = ctx["cfg"], ctx["base"]
    behind = res["gates"]["up_to_date"]["behind_by"]
    if behind is None and pr["number"] in ctx.get("behind", {}):
        # The compare failed: we don't know whether it is up to date. Don't
        # update or merge on a guess.
        res["blockers"].append(f"can't tell whether it is up to date with `{base}` (compare failed) - re-run")
        return True
    stale = behind is None or behind > 0 or pr.get("mergeStateStatus") == "BEHIND"
    needs_update = stale and cfg.get("update") != "none"
    _avoid_failing_rebase(pr, ctx, res, needs_update=needs_update)
    if needs_update and not res["blockers"] and _locked_fork(pr):
        res["blockers"].append(f"behind `{base}` by {behind} and branch cannot be updated (fork)")
    return needs_update


def _next(pr: dict[str, Any], ctx: dict[str, Any], res: dict[str, Any]) -> str:
    if res["blockers"]:
        return "skip"
    if res["gates"]["copilot"]["status"] == "confirm":
        # Everything else is fine; only the user can say whether the comments
        # after the blue/yellow review actually resolve it.
        return "confirm"
    needs_update = _block_on_update(pr, ctx, res)
    checks = res["gates"]["checks"]
    if not res["blockers"] and not needs_update and checks["state"] == "failure":
        res["blockers"].append("CI failing: " + ", ".join(checks["failing"]))
    if res["blockers"]:
        return "skip"
    if needs_update:
        return "update"
    return "wait_checks" if checks["state"] == "pending" else "merge"


def evaluate_pr(pr: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any]:
    """ctx: cfg, viewer, base, rules, repo_uses_copilot, and optionally explicit,
    confirmed, behind, merge_method, merge_checker."""
    author = login(pr.get("author")) or "ghost"
    res: dict[str, Any] = {
        "number": pr["number"],
        "title": pr.get("title"),
        "url": pr.get("url"),
        "author": author,
        "base": pr.get("baseRefName"),
        "head": pr.get("headRefName"),
        "head_sha": pr.get("headRefOid"),
        "excluded": _excluded(pr, author, ctx),
        "blockers": [],
        "warnings": [],
        "gates": {"up_to_date": {"behind_by": None}},
        "next": None,
        "update_method": ctx["cfg"].get("update", "merge"),
    }
    if pr.get("merged"):
        res["merged_elsewhere"] = {
            "by": login(pr.get("mergedBy")),
            "at": pr.get("mergedAt"),
            "head": pr.get("headRefOid"),
        }
    if res["excluded"]:
        res["next"] = "excluded"
        return res
    _run_gates(pr, ctx, res)
    res["next"] = _next(pr, ctx, res)
    return res
