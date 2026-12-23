"""How the queued pull requests touch each other, said before the run starts."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable
from typing import Any

from connections import nodes, truncated
from gates import ACTIONABLE


def note_dependents(queue: list[dict[str, Any]], bases: Iterable[tuple[int, str | None]], base: str) -> None:
    """Stacked PRs: a queued PR whose head branch is the base of other open PRs.
    Merging it makes GitHub retarget them to the default branch (when the
    head branch is deleted on merge), carrying its original commits."""
    by_base = defaultdict(list)
    for number, its_base in bases:
        by_base[its_base or ""].append(number)
    for r in queue:
        dependents = sorted(n for n in by_base.get(r["head"] or "", []) if n != r["number"])
        if not dependents:
            continue
        r["dependents"] = dependents
        refs = ", ".join(f"#{n}" for n in dependents)
        r["warnings"].append(
            f"base of open PR(s) {refs}: merging it retargets them to `{base}` (if its branch is deleted on merge),"
            " still carrying its original commits, which can conflict after a squash; they are NOT part of this run"
        )


def note_overlaps(queue: list[dict[str, Any]], prs: list[dict[str, Any]]) -> None:
    """PRs in the queue touching the same files: the later one may conflict
    once the earlier lands (it is then skipped)."""
    files = {pr["number"]: pr.get("files") for pr in prs}
    paths = {number: {f["path"] for f in nodes(conn)} for number, conn in files.items()}
    going: list[int] = []
    for r in queue:
        number = r["number"]
        if truncated(files[number]):
            r["warnings"].append("more than 100 files changed: the shared-files check only saw the first 100")
        if r["next"] not in ACTIONABLE:
            continue
        shared = {earlier: sorted(paths[number] & paths[earlier]) for earlier in going}
        overlaps = {earlier: common for earlier, common in shared.items() if common}
        if overlaps:
            r["overlaps"] = overlaps
        going.append(number)
