"""Where a commit sits against the base branch, and whether a merge was made by hand."""

from __future__ import annotations

import subprocess
from collections.abc import Callable

import github

MergeChecker = Callable[[str, list[str]], "str | None"]

# A merge of the base has two; an octopus merge can't be redone with merge-tree.
MERGE_PARENTS = 2


def base_membership(repo: str, base: str, since: str) -> Callable[[str], bool]:
    """in_base(sha) for one approved head: one compare call lists the base's
    commits since `since` (the usual case: what a merge of the base brought
    in); only commits beyond that list cost an extra lookup each."""
    ok, data = github.rest(f"repos/{repo}/compare/{since}...{base}")
    known: set[str] = set()
    if ok and isinstance(data, dict):
        known = {c["sha"] for c in data.get("commits") or [] if c.get("sha")}
    cache: dict[str, bool] = {}

    def in_base(sha: str) -> bool:
        if sha in known:
            return True
        if sha not in cache:  # older base history, or beyond the listed commits
            cache[sha] = in_history(repo, base, sha)
        return cache[sha]

    return in_base


def in_history(repo: str, base: str, sha: str) -> bool:
    """True when commit `sha` is in `base`'s history (i.e. an ancestor of it)."""
    ok, data = github.rest(f"repos/{repo}/compare/{sha}...{base}")
    return ok and isinstance(data, dict) and data.get("status") in ("ahead", "identical")


def behind_by(repo: str, base: str, head_sha: str) -> int | None:
    ok, data = github.rest(f"repos/{repo}/compare/{base}...{head_sha}")
    if ok and isinstance(data, dict):
        return int(data.get("behind_by", 0))
    return None


def _git(*args: str, cwd: str | None = None, timeout: int = 120) -> subprocess.CompletedProcess[str] | None:
    """None when git is missing or too slow: the caller then can't tell."""
    try:
        return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, timeout=timeout, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return None


def _have_all(shas: list[str], cwd: str | None) -> bool:
    found = (_git("cat-file", "-e", f"{sha}^{{commit}}", cwd=cwd) for sha in shas)
    return all(p is not None and p.returncode == 0 for p in found)


def merge_check(sha: str, parents: list[str], cwd: str | None = None) -> str | None:
    """Redo a two-parent merge locally and compare it with the real one:
    "clean"    = git merges the parents by itself into the same tree;
    "resolved" = the parents conflict, so someone resolved it by hand;
    "edited"   = no conflict, but the merge commit changes things anyway;
    None       = can't tell (no local clone, objects unavailable, old git)."""
    if len(parents) != MERGE_PARENTS:
        return None
    shas = [sha, *parents]
    if not _have_all(shas, cwd):
        _git("fetch", "--quiet", "--no-tags", "origin", *shas, cwd=cwd)
        if not _have_all(shas, cwd):
            return None
    redone = _git("merge-tree", "--write-tree", *parents, cwd=cwd)
    if redone is None or redone.returncode not in (0, 1):
        return None
    if redone.returncode == 1:
        return "resolved"
    real = _git("rev-parse", f"{sha}^{{tree}}", cwd=cwd)
    if real is None or real.returncode != 0:
        return None
    return "clean" if redone.stdout.split()[0] == real.stdout.strip() else "edited"


def make_merge_checker(repo: str) -> MergeChecker | None:
    """merge_check bound to the current directory, if it is a clone of `repo`."""
    p = _git("remote", "get-url", "origin", timeout=10)
    if p is None or p.returncode != 0:
        return None
    # A remote ends in host/owner/repo, or in host:owner/repo.
    remote = p.stdout.strip().lower().removesuffix(".git").replace(":", "/")
    if not remote.endswith("/" + repo.lower()):
        return None
    cache: dict[str, str | None] = {}

    def check(sha: str, parents: list[str]) -> str | None:
        if sha not in cache:
            cache[sha] = merge_check(sha, parents)
        return cache[sha]

    return check
