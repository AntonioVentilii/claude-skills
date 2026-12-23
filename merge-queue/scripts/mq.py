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
from collections.abc import Sequence
from typing import Any

import github
from arguments import UsageError, parse_heads
from briefing import brief_lines
from heads import diff_heads
from pull_requests import open_prs
from status import read_status
from table import table_lines
from waiting import wait_checks, wait_merged

CHECK_FAIL = {"FAILURE", "CANCELLED", "TIMED_OUT", "ACTION_REQUIRED", "STARTUP_FAILURE", "STALE", "ERROR"}


def cmd_changes(a: argparse.Namespace) -> int:
    before = parse_heads(a.heads)
    if not before:
        raise UsageError("changes: pass --heads N=SHA for every PR in the briefing (its all_heads)")
    print(json.dumps(diff_heads(before, open_prs(a.repo or github.current_repo())), indent=2))
    return 0


def cmd_status(a: argparse.Namespace) -> int:
    out = read_status(a)
    texts = {"table": table_lines, "brief": brief_lines}
    print("\n".join(texts[a.format](out)) if a.format in texts else json.dumps(out, indent=2))
    return 0


def _report(answer: tuple[dict[str, Any], int]) -> int:
    report, code = answer
    print(json.dumps(report))
    return code


def cmd_wait_checks(a: argparse.Namespace) -> int:
    return _report(wait_checks(a))


def cmd_wait_merged(a: argparse.Namespace) -> int:
    return _report(wait_merged(a))


def main(argv: Sequence[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="mq.py", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("status")
    s.add_argument("--repo")
    s.add_argument("--pr", type=int, nargs="*", help="only these PRs, in this order (author filter ignored)")
    s.add_argument("--author", help="me | all | login1,login2")
    s.add_argument("--copilot", choices=["auto", "required", "off"])
    s.add_argument("--update", choices=["rebase", "merge", "none"])
    s.add_argument("--method", choices=["squash", "merge", "rebase"])
    s.add_argument(
        "--confirmed",
        nargs="*",
        metavar="N=REVIEW_ID",
        help="Copilot reviews the user confirmed as resolved: PR number = review_id from the status JSON",
    )
    s.add_argument(
        "--approved-heads",
        nargs="*",
        metavar="N=SHA",
        help="head SHA of each PR as shown in the approved briefing; a PR whose head got new commits since is skipped",
    )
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
    c.add_argument(
        "--heads",
        nargs="*",
        metavar="N=SHA",
        required=True,
        help="all_heads from the briefing's JSON: every PR it saw, queued or not",
    )
    c.set_defaults(fn=cmd_changes)

    m = sub.add_parser("wait-merged")
    m.add_argument("--repo")
    m.add_argument("--pr", type=int, nargs=1, required=True)
    m.add_argument("--timeout-sec", type=int, default=180)
    m.add_argument("--interval", type=int, default=15)
    m.set_defaults(fn=cmd_wait_merged)

    a = p.parse_args(argv)
    try:
        code: int = a.fn(a)
    except (github.GhError, UsageError) as e:
        print(json.dumps({"error": str(e)}))
        return 3
    return code


if __name__ == "__main__":
    sys.exit(main())
