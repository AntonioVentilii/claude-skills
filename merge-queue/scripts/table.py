"""The plain table `status --format table` prints."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any


def _table_row(r: dict[str, Any]) -> Iterator[str]:
    gates = r["gates"]
    ck = gates.get("checks", {})
    yield f"#{r['number']} [{r['next']}] {r['title']} (@{r['author']})"
    if "copilot" in gates:
        yield f"    copilot: {gates['copilot']['status']} - {gates['copilot']['detail']}"
    if "approvals" in gates:
        yield f"    approvals: {gates['approvals']['detail']}"
    yield f"    checks: {ck.get('state')} failing={ck.get('failing')} pending={ck.get('pending')}"
    if "up_to_date" in gates:
        yield f"    behind_by: {gates['up_to_date']['behind_by']}"
    yield from (f"    BLOCKER: {b}" for b in r["blockers"])
    yield from (f"    warn: {w}" for w in r["warnings"])


def table_lines(out: dict[str, Any]) -> Iterator[str]:
    yield (
        f"# {out['repo']} -> {out['base']}  (viewer @{out['viewer']}, perm {out['permission']},"
        f" method {out['merge_method_note']})"
    )
    yield (
        f"# copilot={out['copilot_mode']} uses={out['repo_uses_copilot']}  update={out['config']['update']}"
        f"  author={out['config']['author']}  merge={out['merge_mode']}"
    )
    yield from (f"# NOTE: {n}" for n in out["notes"])
    yield ""
    for r in out["queue"]:
        yield from _table_row(r)
    if out["excluded"]:
        yield "\nExcluded:"
    yield from (f"  #{e['number']} {e['title']} - {e['reason']}" for e in out["excluded"])
