#!/usr/bin/env python3
"""mq.py - gate evaluation and wait helpers for the merge-queue skill.

Stdlib only. Needs an authenticated `gh` CLI (gh auth status).

Subcommands
  status        Evaluate every open PR (or --pr N ...) against the queue gates
                and print the ordered queue with the next action for each PR.
  wait-checks   Block until the PR's head commit has a terminal CI result.
  wait-merged   Block until the PR is merged.
  changes       What changed among ALL open PRs since the briefing (heads
                moved, PRs that appeared, PRs closed or merged).

Exit codes
  status:       0, 3 error
  changes:      0, 3 error
  wait-checks:  0 success or no CI, 1 failure, 2 still pending at timeout, 3 error
  wait-merged:  0 merged, 2 not merged at timeout, 3 error, or closed unmerged
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from typing import Any, NoReturn

import github
from arguments import UsageError, commit_sha, parse_heads, repo_name
from briefing import brief_lines
from heads import diff_heads
from pull_requests import open_prs
from settings import CHOICES
from status import read_status
from table import table_lines
from waiting import ERROR, wait_checks, wait_merged


def cmd_changes(a: argparse.Namespace) -> int:
    before = parse_heads(a.heads, "--heads")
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


def _add_wait(p: argparse.ArgumentParser, timeout: int, interval: int) -> None:
    p.add_argument("--pr", type=int, required=True, help="the PR to wait for")
    p.add_argument("--timeout-sec", type=int, default=timeout, help="how long to wait (%(default)s)")
    p.add_argument("--interval", type=int, default=interval, help="seconds between two looks (%(default)s)")


class _Parser(argparse.ArgumentParser):
    """argparse leaves with 2, which for the wait commands means "still pending"."""

    def error(self, message: str) -> NoReturn:
        raise UsageError(f"{self.prog}: {message}")


def _parser() -> argparse.ArgumentParser:
    p = _Parser(prog="mq.py", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    on_repo = _Parser(add_help=False)
    on_repo.add_argument("--repo", type=repo_name, help="owner/repo; the one of the current clone when left out")

    s = sub.add_parser("status", parents=[on_repo], help="every open PR judged, and what to do with each next")
    s.add_argument("--pr", nargs="+", metavar="N", help="only these PRs, in this order (author filter ignored)")
    s.add_argument("--author", help="me | all | login1,login2")
    s.add_argument("--copilot", choices=CHOICES["copilot"], help="whether a Copilot review is needed")
    s.add_argument("--update", choices=CHOICES["update"], help="how a PR behind the base is brought up to date")
    s.add_argument("--method", choices=CHOICES["method"], help="how PRs are merged, if the repository allows it")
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
    s.add_argument(
        "--format", choices=["json", "table", "brief"], default="json", help="json to act on, the others to read"
    )
    s.set_defaults(fn=cmd_status)

    c = sub.add_parser("changes", parents=[on_repo], help="what changed among open PRs since the briefing")
    c.add_argument(
        "--heads",
        nargs="*",
        metavar="N=SHA",
        required=True,
        help="all_heads from the briefing's JSON: every PR it saw, queued or not",
    )
    c.set_defaults(fn=cmd_changes)

    w = sub.add_parser("wait-checks", parents=[on_repo], help="wait for the CI of a PR's head commit")
    _add_wait(w, timeout=540, interval=20)
    w.add_argument("--not-sha", type=commit_sha, help="wait until the head is no longer this sha (after an update)")
    w.add_argument("--settle-sec", type=int, default=90, help="how long without any check means there is no CI")
    w.set_defaults(fn=cmd_wait_checks)

    m = sub.add_parser("wait-merged", parents=[on_repo], help="wait until a PR is merged")
    _add_wait(m, timeout=180, interval=15)
    m.set_defaults(fn=cmd_wait_merged)
    return p


def main(argv: Sequence[str] | None = None) -> int:
    try:
        a = _parser().parse_args(argv)
        code: int = a.fn(a)
    except (github.GhError, UsageError) as e:
        print(json.dumps({"error": str(e)}))
        return ERROR
    return code


if __name__ == "__main__":
    sys.exit(main())
