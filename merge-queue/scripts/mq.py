#!/usr/bin/env python3
"""mq.py - gate evaluation and wait helpers for the merge-queue skill.

Stdlib only. Needs an authenticated `gh` CLI (gh auth status).

Subcommands
  status        Evaluate every open PR (or --pr N ...) against the queue gates
                and print the ordered queue with the next action for each PR.
  wait-checks   Block until the PR's head commit has a terminal CI result.
  wait-merged   Block until the PR is merged (after arming auto-merge).
  changes       What changed among ALL open PRs since the briefing (heads
                moved, PRs that appeared, PRs closed or merged).

Exit codes
  status:       0 always (unless gh/repo errors -> 3)
  wait-checks:  0 success or no CI, 1 failure, 2 still pending at timeout, 3 error
  wait-merged:  0 merged, 2 not merged at timeout, 3 error
"""
from __future__ import annotations

import argparse
import json
import sys
import time

import github
from arguments import UsageError, parse_confirmed, parse_heads
from briefing import brief_lines
from checks import checks_summary
from commits import base_membership, behind_by, make_merge_checker
from connections import nodes, truncated
from copilot import repo_uses_copilot
from gates import evaluate_pr
from heads import apply_head_change, classify_head_change, diff_heads
from pull_requests import fetch_one, fetch_repo, open_pr_bases, open_prs
from rules import choose_method, fetch_rules
from settings import apply_cli_overrides, load_config
from table import table_lines

CHECK_FAIL = {"FAILURE", "CANCELLED", "TIMED_OUT", "ACTION_REQUIRED", "STARTUP_FAILURE", "STALE", "ERROR"}


def cmd_changes(a) -> int:
    before = parse_heads(a.heads)
    if not before:
        raise UsageError("changes: pass --heads N=SHA for every PR in the briefing (its all_heads)")
    repo = a.repo or github.current_repo()
    print(json.dumps(diff_heads(before, open_prs(repo)), indent=2))
    return 0


def cmd_status(a) -> int:
    # Validate everything before any network call.
    if getattr(a, "approved_heads", None) == []:
        raise UsageError("--approved-heads given without values: pass N=SHA for every approved PR, or omit it")
    approved = parse_heads(getattr(a, "approved_heads", None))
    confirmed = parse_confirmed(getattr(a, "confirmed", None))
    repo = a.repo or github.current_repo()
    cfg = apply_cli_overrides(load_config(repo), a)
    # Local clone of this repo: lets the script redo merges of the base to
    # tell clean ones from conflicts resolved by hand (GitHub's API can't).
    merge_checker = make_merge_checker(repo)
    meta, prs, viewer = fetch_repo(repo, a.pr)
    # Only PRs into the repository's default branch are ever queued (by design).
    base = (meta.get("defaultBranchRef") or {}).get("name") or "main"
    rules = fetch_rules(repo, base)
    # GitHub computes mergeability lazily: the first read is often UNKNOWN.
    for i, pr in enumerate(prs):
        for delay in (2, 4, 6):
            if pr.get("mergeable") != "UNKNOWN" or pr.get("baseRefName") != base:
                break
            time.sleep(delay)
            pr = prs[i] = fetch_one(repo, pr["number"])
    uses = cfg.get("copilot") == "auto" and (bool(rules.get("copilot_review")) or repo_uses_copilot(repo, prs))
    method, method_note = choose_method(meta, rules, cfg.get("method", "squash"))
    ctx = {"cfg": cfg, "viewer": viewer, "base": base, "rules": rules, "repo_uses_copilot": uses, "merge_method": method,
           "explicit": bool(a.pr), "behind": {}, "confirmed": confirmed,
           "merge_checker": merge_checker}

    # First pass without behind info, then compute behind only for PRs still in play.
    prelim = [evaluate_pr(pr, ctx) for pr in prs]
    for pr, r in zip(prs, prelim):
        if r["next"] != "excluded":
            ctx["behind"][pr["number"]] = behind_by(repo, base, pr["headRefOid"])
    results = [evaluate_pr(pr, ctx) for pr in prs]
    if not a.pr:
        results.sort(key=lambda r: r["number"])

    # Heads the user approved in the briefing: anything else pushed since
    # (other than merges of the base) is not what they said go to.
    unchecked = []
    for r in results:
        if r["next"] == "excluded":
            continue
        want = approved.get(r["number"])
        if not want:
            if approved:
                unchecked.append(r["number"])
                if r["next"] in ("update", "merge", "wait_checks", "confirm"):
                    r["blockers"].append("no approved head given for it: can't check it against the briefing")
                    r["next"] = "skip"
            continue
        if (r["head_sha"] or "").lower().startswith(want):
            continue
        ok, cmp_ = github.rest(f"repos/{repo}/compare/{want}...{r['head_sha']}")
        if ok and isinstance(cmp_, dict):
            change = classify_head_change(cmp_, base, in_base=base_membership(repo, base, want),
                                          merge_checker=merge_checker)
        else:
            change = {"kind": "unverified", "error": str(cmp_).strip().splitlines()[0][:160] if cmp_ else "no response"}
        apply_head_change(r, want, change)

    # Stacked PRs: a queued PR whose head branch is the base of other open PRs.
    # Merging it makes GitHub retarget them to the default branch (when the
    # head branch is deleted on merge), carrying its original commits.
    by_base: dict[str, list[int]] = {}
    bases = [(pr["number"], pr.get("baseRefName")) for pr in prs]
    if a.pr:  # --pr fetched only some PRs: stacked ones are among the others
        try:
            bases = open_pr_bases(repo)
        except github.GhError:
            pass
    for n, b in bases:
        by_base.setdefault(b or "", []).append(n)
    for r in results:
        deps = sorted(n for n in by_base.get(r["head"] or "", []) if n != r["number"])
        if r["next"] != "excluded" and deps:
            r["dependents"] = deps
            r["warnings"].append(
                "base of open PR(s) " + ", ".join(f"#{n}" for n in deps) + ": merging it retargets them to "
                f"`{base}` (if its branch is deleted on merge), still carrying its original commits, which can "
                "conflict after a squash; they are NOT part of this run")

    # PRs in the queue touching the same files: the later one may conflict
    # once the earlier lands (it is then skipped). Said up front.
    files_of = {pr["number"]: {f["path"] for f in nodes(pr.get("files"))} for pr in prs}
    for r, pr in zip(results, prs):
        if r["next"] != "excluded" and truncated(pr.get("files")):
            r["warnings"].append("more than 100 files changed: the shared-files check only saw the first 100")
    goers = [r for r in results if r["next"] in ("update", "merge", "wait_checks", "confirm")]
    for i, r in enumerate(goers):
        shared = {}
        for earlier in goers[:i]:
            common = sorted(files_of.get(r["number"], set()) & files_of.get(earlier["number"], set()))
            if common:
                shared[earlier["number"]] = common
        if shared:
            r["overlaps"] = shared

    if not method:
        for r in results:
            if r["next"] in ("update", "merge", "wait_checks", "confirm"):
                r["blockers"].append("no merge method is allowed by the repo settings and branch rules")
                r["next"] = "skip"

    perm = meta.get("viewerPermission")
    notes = []
    if not method:
        notes.append(f"no merge method available ({method_note}): nothing can be merged")
    if not merge_checker:
        notes.append(f"not run inside a clone of {repo}: merges of the base can't be checked for conflicts"
                     " resolved by hand")
    if unchecked:
        notes.append("no approved head given for " + ", ".join(f"#{n}" for n in unchecked)
                     + ": their head was NOT checked against the briefing")
    if perm not in ("WRITE", "MAINTAIN", "ADMIN"):
        notes.append(f"viewer permission is {perm}: you cannot update or merge here")
    if rules.get("merge_queue"):
        notes.append("this branch has a native GitHub merge queue: `gh pr merge --auto` will enqueue instead of merging")
    auto = bool(cfg.get("auto_merge")) and bool(meta.get("autoMergeAllowed"))
    if cfg.get("auto_merge") and not meta.get("autoMergeAllowed"):
        notes.append("auto_merge is on in the config but not available in this repo: merging directly")

    out = {
        "repo": repo, "viewer": viewer, "base": base, "private": meta.get("isPrivate"),
        "permission": perm, "auto_merge_allowed": meta.get("autoMergeAllowed"),
        "merge_mode": "auto" if auto else "direct",
        "delete_branch_on_merge": meta.get("deleteBranchOnMerge"),
        "merge_method": method, "merge_method_note": method_note,
        "copilot_mode": cfg.get("copilot"), "repo_uses_copilot": uses if cfg.get("copilot") == "auto" else None,
        "config": {k: cfg.get(k) for k in ("author", "copilot", "update", "method", "wait_timeout_minutes", "auto_merge", "rebase_fallback")},
        "rules": rules, "notes": notes,
        "queue": [r for r in results if r["next"] != "excluded"],
        "excluded": [{"number": r["number"], "title": r["title"], "author": r["author"], "reason": r["excluded"]} for r in results if r["next"] == "excluded"],
        # every PR this status saw, queued or not: feed it to `changes --heads` at the end of the run
        "all_heads": {str(r["number"]): (r["head_sha"] or "")[:12] for r in results if r.get("head_sha")},
    }
    if a.format == "table":
        print("\n".join(table_lines(out)))
    elif a.format == "brief":
        print("\n".join(brief_lines(out)))
    else:
        print(json.dumps(out, indent=2, default=lambda o: sorted(o) if isinstance(o, (set, frozenset)) else str(o)))
    return 0




def cmd_wait_checks(a) -> int:
    repo = a.repo or github.current_repo()
    deadline = time.time() + a.timeout_sec
    first_seen_new_head = None
    seen_head = None
    last = None
    first = fetch_one(repo, a.pr[0])
    required = fetch_rules(repo, first.get("baseRefName") or "main").get("required_checks")
    while True:
        pr = fetch_one(repo, a.pr[0])
        sha = pr.get("headRefOid")
        if a.not_sha and sha and sha.startswith(a.not_sha):
            # Server-side update not visible yet.
            last = {"result": "pending", "reason": "waiting for the updated head commit", "head": sha}
        else:
            if sha != seen_head:  # a new head: its checks may still be registering
                seen_head, first_seen_new_head = sha, time.time()
            ck = checks_summary(pr, required)
            last = {"result": ck["state"], "head": sha, "failing": ck["failing"], "pending": ck["pending"], "passed": ck["passed"]}
            if ck["state"] == "failure":
                print(json.dumps(last))
                return 1
            if ck["state"] == "success" and time.time() - first_seen_new_head >= min(a.settle_sec, 30):
                # Short settle so late-registering workflows get a chance to appear.
                pr2 = fetch_one(repo, a.pr[0])
                ck2 = checks_summary(pr2, required)
                if ck2["state"] == "success" and pr2.get("headRefOid") == sha:
                    last.update(passed=ck2["passed"])
                    print(json.dumps(last))
                    return 0
            if ck["state"] == "none" and time.time() - first_seen_new_head >= a.settle_sec:
                last["reason"] = f"no checks registered after {a.settle_sec}s: treating as no CI"
                print(json.dumps(last))
                return 0
        if time.time() >= deadline:
            print(json.dumps(last))
            return 2
        time.sleep(a.interval)


def cmd_wait_merged(a) -> int:
    repo = a.repo or github.current_repo()
    deadline = time.time() + a.timeout_sec
    while True:
        pr = fetch_one(repo, a.pr[0])
        if pr.get("merged"):
            print(json.dumps({"result": "merged"}))
            return 0
        if pr.get("state") == "CLOSED":
            print(json.dumps({"result": "closed"}))
            return 3
        if time.time() >= deadline:
            print(json.dumps({
                "result": "not_merged", "mergeStateStatus": pr.get("mergeStateStatus"),
                "reviewDecision": pr.get("reviewDecision"), "autoMerge": pr.get("autoMergeRequest"),
                "checks": checks_summary(pr),
            }))
            return 2
        time.sleep(a.interval)


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="mq.py", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("status")
    s.add_argument("--repo")
    s.add_argument("--pr", type=int, nargs="*", help="only these PRs, in this order (author filter ignored)")
    s.add_argument("--author", help="me | all | login1,login2")
    s.add_argument("--copilot", choices=["auto", "required", "off"])
    s.add_argument("--update", choices=["rebase", "merge", "none"])
    s.add_argument("--method", choices=["squash", "merge", "rebase"])
    s.add_argument("--confirmed", nargs="*", metavar="N=REVIEW_ID",
                   help="Copilot reviews the user confirmed as resolved: PR number = review_id from the status JSON")
    s.add_argument("--approved-heads", nargs="*", metavar="N=SHA",
                   help="head SHA of each PR as shown in the approved briefing; a PR whose head got new commits since is skipped")
    s.add_argument("--format", choices=["json", "table", "brief"], default="json")
    s.set_defaults(fn=cmd_status)

    w = sub.add_parser("wait-checks")
    w.add_argument("--repo")
    w.add_argument("--pr", type=int, nargs=1, required=True)
    w.add_argument("--not-sha", help="wait until the head is no longer this sha (after an update)")
    w.add_argument("--timeout-sec", type=int, default=540)
    w.add_argument("--settle-sec", type=int, default=90)
    w.add_argument("--interval", type=int, default=20)
    w.set_defaults(fn=cmd_wait_checks)

    c = sub.add_parser("changes", help="what changed among open PRs since the briefing")
    c.add_argument("--repo")
    c.add_argument("--heads", nargs="*", metavar="N=SHA", required=True,
                   help="all_heads from the briefing's JSON: every PR it saw, queued or not")
    c.set_defaults(fn=cmd_changes)

    m = sub.add_parser("wait-merged")
    m.add_argument("--repo")
    m.add_argument("--pr", type=int, nargs=1, required=True)
    m.add_argument("--timeout-sec", type=int, default=180)
    m.add_argument("--interval", type=int, default=15)
    m.set_defaults(fn=cmd_wait_merged)

    a = p.parse_args(argv)
    try:
        return a.fn(a)
    except (github.GhError, UsageError) as e:
        print(json.dumps({"error": str(e)}))
        return 3


if __name__ == "__main__":
    sys.exit(main())
