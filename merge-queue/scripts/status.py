"""The status of the queue: every open pull request judged, with the notes about the run."""

from __future__ import annotations

import argparse
import time
from typing import Any

import github
from arguments import UsageError, parse_confirmed, parse_heads, parse_numbers
from commits import MergeChecker, base_membership, behind_by, make_merge_checker
from copilot import repo_uses_copilot
from gates import ACTIONABLE, evaluate_pr, exclusion
from heads import apply_head_change, classify_head_change
from pull_requests import fetch_one, fetch_repo, open_prs
from relations import note_dependents, note_overlaps
from rules import choose_method, fetch_rules
from settings import apply_cli_overrides, load_config, who_is_me

MERGEABLE_RETRIES = (2, 4, 6)  # seconds
SHOWN_SETTINGS = ("author", "copilot", "update", "method", "wait_timeout_minutes", "auto_merge", "rebase_fallback")
NO_LIST = "the list of open PRs couldn't be read: PRs stacked on these ones may be missing from the warnings"
CAN_WRITE = ("WRITE", "MAINTAIN", "ADMIN")


def _settle_mergeability(repo: str, prs: list[dict[str, Any]], ctx: dict[str, Any]) -> list[dict[str, Any]]:
    """GitHub computes mergeability lazily: the first read is often UNKNOWN.
    Worth waiting for only on the PRs that belong to the queue."""
    settled = []
    for pr in prs:
        for delay in MERGEABLE_RETRIES:
            if pr.get("mergeable") != "UNKNOWN" or exclusion(pr, ctx):
                break
            time.sleep(delay)
            pr = fetch_one(repo, pr["number"])
        settled.append(pr)
    return settled


def _judge(repo: str, prs: list[dict[str, Any]], ctx: dict[str, Any]) -> list[dict[str, Any]]:
    """Only the PRs that belong to the queue cost a call to learn how far behind they are."""
    in_play = [pr for pr in prs if not exclusion(pr, ctx)]
    behind = {pr["number"]: behind_by(repo, ctx["base"], pr["headRefOid"]) for pr in in_play}
    return [evaluate_pr(pr, {**ctx, "behind": behind}) for pr in prs]


def _stop(queue: list[dict[str, Any]], blocker: str) -> None:
    for r in queue:
        if r["next"] in ACTIONABLE:
            r["blockers"].append(blocker)
            r["next"] = "skip"


def _head_change(
    repo: str, base: str, approved: str, current: str, merge_checker: MergeChecker | None
) -> dict[str, Any]:
    ok, compare = github.rest(f"repos/{repo}/compare/{approved}...{current}")
    if ok and isinstance(compare, dict):
        return classify_head_change(compare, base, base_membership(repo, base, approved), merge_checker)
    error = str(compare).strip().splitlines()[0][:160] if compare else "no response"
    return {"kind": "unverified", "error": error}


def _check_heads(queue: list[dict[str, Any]], approved: dict[int, str], ctx: dict[str, Any], repo: str) -> list[int]:
    """Heads the user approved in the briefing: anything else pushed since
    (other than merges of the base) is not what they said go to. Returns the
    PRs there was no approved head for."""
    if not approved:
        return []
    unchecked = [r for r in queue if r["number"] not in approved]
    _stop(unchecked, "no approved head given for it: can't check it against the briefing")
    for r in queue:
        wanted, current = approved.get(r["number"]), r["head_sha"] or ""
        if wanted and not current.lower().startswith(wanted):
            apply_head_change(r, wanted, _head_change(repo, ctx["base"], wanted, current, ctx["merge_checker"]))
    return [r["number"] for r in unchecked]


def _every_open(repo: str) -> list[dict[str, Any]] | None:
    """With --pr, stacked PRs are among those not read: ask for all of them.
    They only make a warning, so not getting them (None) becomes a note."""
    try:
        return open_prs(repo)
    except github.GhError:
        return None


def _notes(repo: str, meta: dict[str, Any], ctx: dict[str, Any], method_note: str, unchecked: list[int]) -> list[str]:
    refs = ", ".join(f"#{n}" for n in unchecked)
    permission = meta.get("viewerPermission")
    said = [
        (not ctx["merge_method"], f"no merge method available ({method_note}): nothing can be merged"),
        (
            not ctx["merge_checker"],
            f"not run inside a clone of {repo}: merges of the base can't be checked for conflicts resolved by hand",
        ),
        (unchecked, f"no approved head given for {refs}: their head was NOT checked against the briefing"),
        (permission not in CAN_WRITE, f"viewer permission is {permission}: you cannot update or merge here"),
        (
            ctx["rules"]["protection_hidden"],
            f"only an admin can read the classic protection of `{ctx['base']}`: what it asks, if anything, isn't"
            " listed here, and GitHub still enforces it",
        ),
        (
            ctx["rules"].get("merge_queue"),
            "this branch has a native GitHub merge queue: `gh pr merge --auto` will enqueue instead of merging",
        ),
        (
            ctx["cfg"]["auto_merge"] and not meta.get("autoMergeAllowed"),
            "auto_merge is on in the config but not available in this repo: merging directly",
        ),
    ]
    return [note for holds, note in said if holds]


def read_status(a: argparse.Namespace) -> dict[str, Any]:
    # Validate everything before any network call.
    only, approved, confirmed = parse_numbers(a.pr), parse_heads(a.approved_heads), parse_confirmed(a.confirmed)
    if a.approved_heads is not None and not approved:
        raise UsageError("--approved-heads given without values: pass N=SHA for every approved PR, or omit it")
    repo = a.repo or github.current_repo()
    cfg = apply_cli_overrides(load_config(repo), a)
    meta, prs, viewer = fetch_repo(repo, only)
    cfg["author"] = who_is_me(cfg["author"], viewer)
    # Only PRs into the repository's default branch are ever queued (by design).
    base = (meta.get("defaultBranchRef") or {}).get("name") or "main"
    rules = fetch_rules(repo, base)
    detects = cfg["copilot"] == "auto"
    method, method_note = choose_method(meta, rules, cfg["method"])
    ctx = {
        "cfg": cfg,
        "viewer": viewer,
        "base": base,
        "rules": rules,
        "repo_uses_copilot": detects and (bool(rules["copilot_review"]) or repo_uses_copilot(repo, prs)),
        "merge_method": method,
        "explicit": bool(only),
        "confirmed": confirmed,
        # In a clone of this repo the script can redo merges of the base, to
        # tell clean ones from conflicts resolved by hand (GitHub's API can't).
        "merge_checker": make_merge_checker(repo),
    }
    prs = _settle_mergeability(repo, prs, ctx)
    results = _judge(repo, prs, ctx)
    if not only:
        results.sort(key=lambda r: r["number"])
    queue = [r for r in results if r["next"] != "excluded"]
    unchecked = _check_heads(queue, approved, ctx, repo)
    every_open = _every_open(repo) if only else prs
    note_dependents(queue, prs if every_open is None else every_open, base)
    note_overlaps(queue, prs)
    if not method:
        _stop(queue, "no merge method is allowed by the repo settings and branch rules")
    return {
        "repo": repo,
        "viewer": viewer,
        "base": base,
        "private": meta.get("isPrivate"),
        "permission": meta.get("viewerPermission"),
        "auto_merge_allowed": meta.get("autoMergeAllowed"),
        "merge_mode": "auto" if cfg["auto_merge"] and meta.get("autoMergeAllowed") else "direct",
        "delete_branch_on_merge": meta.get("deleteBranchOnMerge"),
        "merge_method": method,
        "merge_method_note": method_note,
        "copilot_mode": cfg["copilot"],
        "repo_uses_copilot": ctx["repo_uses_copilot"] if detects else None,
        "config": {k: cfg[k] for k in SHOWN_SETTINGS},
        "rules": rules,
        "notes": _notes(repo, meta, ctx, method_note, unchecked) + ([NO_LIST] if every_open is None else []),
        "queue": queue,
        "excluded": [
            {"number": r["number"], "title": r["title"], "author": r["author"], "reason": r["excluded"]}
            for r in results
            if r["next"] == "excluded"
        ],
        # every PR this status saw, queued or not: feed it to `changes --heads` at the end of the run
        "all_heads": {str(r["number"]): r["head_sha"][:12] for r in results if r["head_sha"]},
    }
