"""Waiting for CI on a head, or for a merge to land."""

from __future__ import annotations

import argparse
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import github
from checks import checks_summary
from pull_requests import fetch_one
from rules import fetch_rules

# Exit codes of the script, explained in the docstring of mq.py.
DONE, FAILED, PENDING, ERROR = 0, 1, 2, 3
# Late workflows get this long to register after the first ones are green.
MAX_GREEN_SETTLE_SEC = 30

Report = tuple[dict[str, Any], "int | None"]


def _poll(look: Callable[[], Report], a: argparse.Namespace) -> tuple[dict[str, Any], int]:
    """Look until there is an exit code, or the time is up."""
    deadline = time.time() + a.timeout_sec
    while True:
        report, code = look()
        if code is not None:
            return report, code
        if time.time() >= deadline:
            return report, PENDING
        time.sleep(a.interval)


@dataclass
class _Head:
    """The head being watched, and since when: its checks may still be registering."""

    sha: str | None = None
    since: float = 0


def wait_checks(a: argparse.Namespace) -> tuple[dict[str, Any], int]:
    repo, number = a.repo or github.current_repo(), a.pr
    base = fetch_one(repo, number).get("baseRefName") or "main"
    required = fetch_rules(repo, base)["required_checks"]
    head = _Head()

    def still_green(sha: str | None) -> dict[str, Any] | None:
        again = fetch_one(repo, number)
        ck = checks_summary(again, required)
        return ck if ck["state"] == "success" and again.get("headRefOid") == sha else None

    def look() -> Report:
        pr = fetch_one(repo, number)
        sha = pr.get("headRefOid")
        if a.not_sha and sha and sha.startswith(a.not_sha):
            # Server-side update not visible yet.
            return {"result": "pending", "reason": "waiting for the updated head commit", "head": sha}, None
        if sha != head.sha:
            head.sha, head.since = sha, time.time()
        ck = checks_summary(pr, required)
        report = {"result": ck["state"], "head": sha, **{k: ck[k] for k in ("failing", "pending", "passed")}}
        quiet = time.time() - head.since
        if ck["state"] == "failure":
            return report, FAILED
        if ck["state"] == "success" and quiet >= min(a.settle_sec, MAX_GREEN_SETTLE_SEC):
            settled = still_green(sha)
            if settled:
                return {**report, "passed": settled["passed"]}, DONE
        if ck["state"] == "none" and quiet >= a.settle_sec:
            return {**report, "reason": f"no checks registered after {a.settle_sec}s: treating as no CI"}, DONE
        return report, None

    return _poll(look, a)


def wait_merged(a: argparse.Namespace) -> tuple[dict[str, Any], int]:
    repo, number = a.repo or github.current_repo(), a.pr

    def look() -> Report:
        pr = fetch_one(repo, number)
        if pr.get("merged"):
            return {"result": "merged"}, DONE
        if pr.get("state") == "CLOSED":
            return {"result": "closed"}, ERROR
        waiting = {
            "result": "not_merged",
            "mergeStateStatus": pr.get("mergeStateStatus"),
            "reviewDecision": pr.get("reviewDecision"),
            "autoMerge": pr.get("autoMergeRequest"),
            "checks": checks_summary(pr),
        }
        return waiting, None

    return _poll(look, a)
