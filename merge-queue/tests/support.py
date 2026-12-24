"""Pull requests, reviews and a whole `status` run, built for the tests."""

import argparse
import contextlib
import io
import json
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from typing import Any
from unittest import mock

from context import github, mq, settings, status

Json = dict[str, Any]

CP = {"login": "copilot-pull-request-reviewer", "__typename": "Bot"}
ME = {"login": "antonio", "__typename": "User"}
BOB = {"login": "bob", "__typename": "User"}
CODECOV = {"login": "codecov", "__typename": "Bot"}
CLAUDE = {"login": "claude", "__typename": "Bot"}

GREEN = "## Pull request overview\n🟢 **Approval recommended** \u2014 small, safe change."
BLUE = "🔵 **Needs a closer look** \u2014 touches auth."
YELLOW = "🟡 **Changes recommended** \u2014 bug in loop."

LATER = "2026-11-01T11:00:00Z"  # an hour after the review that review() builds


def conn(*items: Json) -> Json:
    return {"nodes": list(items)}


def check_run(conclusion: str | None = "SUCCESS", name: str = "ci") -> Json:
    done = "COMPLETED" if conclusion else "IN_PROGRESS"
    return {"__typename": "CheckRun", "name": name, "status": done, "conclusion": conclusion}


def head_checks(contexts: Json, state: str | None = None, oid: str = "abc") -> Json:
    """`commits` of a PR whose head has these checks."""
    return conn({"commit": {"oid": oid, "statusCheckRollup": {"state": state, "contexts": contexts}}})


def pr(**changes: Any) -> Json:
    """A green, mergeable pull request."""
    base = {
        "number": 1,
        "title": "feat: thing",
        "url": "u",
        "isDraft": False,
        "state": "OPEN",
        "merged": False,
        "author": ME,
        "baseRefName": "main",
        "headRefName": "feat/thing",
        "headRefOid": "abc",
        "isCrossRepository": False,
        "maintainerCanModify": True,
        "labels": conn(),
        "mergeable": "MERGEABLE",
        "mergeStateStatus": "CLEAN",
        "reviewDecision": None,
        "autoMergeRequest": None,
        "reviewRequests": conn(),
        "reviews": conn(),
        "comments": conn(),
        "reviewThreads": conn(),
        "commits": head_checks(conn(check_run()), "SUCCESS", changes.get("headRefOid", "abc")),
    }
    return {**base, **changes}


def review(
    body: str, at: str = "2026-11-01T10:00:00Z", author: Json = CP, state: str = "COMMENTED", rid: str = "R1"
) -> Json:
    return {"id": rid, "author": author, "state": state, "body": body, "submittedAt": at}


def reviewed(body: str = GREEN, **changes: Any) -> Json:
    """A pull request with one Copilot review."""
    return pr(reviews=conn(review(body)), **changes)


def comment(author: Json = ME, at: str = LATER, url: str = "https://x/c1") -> Json:
    return {"url": url, "author": author, "createdAt": at}


def thread(*, resolved: bool) -> Json:
    """A thread Copilot opened with the review that review() builds."""
    first = {"author": CP, "createdAt": "2026-11-01T10:00:00Z", "pullRequestReview": {"id": "R1"}}
    return {"isResolved": resolved, "comments": conn(first)}


def commit(oid: str, *parents: str) -> Json:
    """An item of `prCommits`; more than one parent makes it a merge."""
    return {"commit": {"oid": oid, "parents": {"totalCount": len(parents), "nodes": [{"oid": p} for p in parents]}}}


def pr_commits(*items: Json) -> Json:
    return {"totalCount": len(items), "nodes": list(items)}


def carried(*merged_prs: int) -> Json:
    """`prCommits` of a PR that still carries commits of other, merged PRs."""
    theirs = [
        {"commit": {**commit(f"c{n}", "p")["commit"], "associatedPullRequests": conn({"number": n, "merged": True})}}
        for n in merged_prs
    ]
    return pr_commits(*theirs, commit("own", "p"))


def ctx(cfg: Json | None = None, **changes: Any) -> Json:
    """What evaluate_pr takes besides the pull request."""
    base = {
        "cfg": {**settings.DEFAULTS, **(cfg or {})},
        "viewer": "antonio",
        "base": "main",
        "rules": {"required_approvals": 0, "thread_resolution": False},
        "repo_uses_copilot": True,
        "explicit": False,
        "behind": {1: 0},
    }
    return {**base, **changes}


def merge_commit(base: str = "main") -> Json:
    """A merge as the REST compare lists it."""
    return {
        "sha": "m1",
        "parents": [{"sha": "a"}, {"sha": "b"}],
        "commit": {"message": f"Merge branch '{base}' into feature\n\nbody"},
    }


def plain_commit(message: str = "fix: tweak") -> Json:
    return {"sha": "p1", "parents": [{"sha": "a"}], "commit": {"message": message}}


# What compare <approved>...<new head> really returns after someone merges
# origin/main: the base's own commits AND the merge commit.
MAIN_MERGED_IN: Json = {
    "status": "ahead",
    "commits": [
        {"sha": "m652", "parents": [{"sha": "m0"}], "commit": {"message": "feat(finanza): … (#652)"}},
        {
            "sha": "5ef59a4",
            "parents": [{"sha": "approved"}, {"sha": "m652"}],
            "commit": {"message": "Merge origin/main into av/sicurezza-infrastruttura-meno-rumore"},
        },
    ],
}

DEFAULT_RULES = [
    {
        "type": "pull_request",
        "parameters": {
            "required_approving_review_count": 0,
            "require_code_owner_review": True,
            "allowed_merge_methods": ["squash", "rebase"],
        },
    }
]


def fake_rest(
    rules: list[Json], compare: Json | None, base_commits: Iterable[str]
) -> Callable[[str], tuple[bool, Any]]:
    def rest(path: str) -> tuple[bool, Any]:
        if "/rules/branches/" in path:
            return True, rules
        if "/compare/" in path and path.endswith("...main"):
            # base history: <since>...main lists the base's commits; <sha>...main
            # says whether sha is an ancestor of main ("ahead") or not.
            since = path.rsplit("/compare/", 1)[1].split("...")[0]
            state = "ahead" if since in base_commits else "behind"
            return True, {"status": state, "commits": [{"sha": c} for c in base_commits]}
        if "/compare/" in path and compare is not None:
            return True, compare
        return False, "gh: Branch not protected (HTTP 404)"

    return rest


@dataclass(frozen=True)
class Answers:
    """What GitHub and the clone answer during a `status` run, and the flags it gets."""

    rules: list[Json] = field(default_factory=lambda: DEFAULT_RULES)
    meta: Json = field(default_factory=dict)
    cfg: Json = field(default_factory=dict)
    only: list[int] | None = None
    approved_heads: list[str] | None = None
    compare: Json | None = None
    open_prs: list[Json] | Exception | None = None
    base_commits: Iterable[str] = ("b", "m652")
    merge_checker: Callable[[str, list[str]], str | None] | None = None


def run_status(prs: list[Json], fmt: str = "json", **answers: Any) -> str:
    """What `status` prints, with GitHub and the clone replaced by `Answers(**answers)`."""
    given = Answers(**answers)
    repo = {
        "isPrivate": True,
        "viewerPermission": "ADMIN",
        "defaultBranchRef": {"name": "main"},
        "autoMergeAllowed": True,
        "squashMergeAllowed": True,
        "mergeCommitAllowed": True,
        "rebaseMergeAllowed": True,
        **given.meta,
    }
    flags = dict.fromkeys(("author", "copilot", "update", "method", "confirmed"))
    args = argparse.Namespace(
        repo="o/r",
        pr=given.only and [str(n) for n in given.only],
        format=fmt,
        approved_heads=given.approved_heads,
        **flags,
    )
    replaced = {
        "fetch_repo": (repo, prs, "antonio"),
        "open_prs": prs if given.open_prs is None else given.open_prs,
        "make_merge_checker": given.merge_checker,
        "repo_uses_copilot": True,
        "behind_by": 0,
        "load_config": {**settings.DEFAULTS, **given.cfg},
    }
    printed = io.StringIO()
    with contextlib.ExitStack() as stack:
        for name, answer in replaced.items():
            failing = answer if isinstance(answer, Exception) else None
            stack.enter_context(mock.patch.object(status, name, return_value=answer, side_effect=failing))
        rest = fake_rest(given.rules, given.compare, given.base_commits)
        stack.enter_context(mock.patch.object(github, "rest", side_effect=rest))
        stack.enter_context(contextlib.redirect_stdout(printed))
        code = mq.cmd_status(args)
    if code != 0:
        raise AssertionError(f"status exited with {code}")
    return printed.getvalue()


def status_json(prs: list[Json], **answers: Any) -> Json:
    out: Json = json.loads(run_status(prs, **answers))
    return out


def row(text: str, number: int) -> str:
    """The line of a PR in the table of the briefing."""
    return next(line for line in text.splitlines() if line.startswith(f"| [#{number}]"))


def by_number(out: Json) -> dict[int, Json]:
    return {r["number"]: r for r in out["queue"]}


def run_main(*argv: str) -> tuple[int, str]:
    """Exit code and output of the script."""
    printed = io.StringIO()
    with contextlib.redirect_stdout(printed):
        code: int = mq.main(argv)
    return code, printed.getvalue()
