"""The briefing `status --format brief` prints for people.

Written in English; the agent presents it in the user's language."""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from typing import Any

from copilot import BLOCKING, own_commits, unseen_by_copilot
from gates import ACTIONABLE

COLOR = {"green": "🟢", "blue": "🔵", "yellow": "🟡", "none": "⚪"}
SHOWN_PATHS = 3


def _refs(numbers: Iterable[int]) -> str:
    return ", ".join(f"#{n}" for n in numbers)


def _row(*cells: str) -> str:
    """A line of a Markdown table: a `|` in a title would open a new column."""
    return "| " + " | ".join(cell.replace("|", "\\|") for cell in cells) + " |"


def _behind(r: dict[str, Any]) -> int | None:
    behind: int | None = r["gates"]["up_to_date"]["behind_by"]
    return behind


def _checks_text(ck: dict[str, Any]) -> str:
    named = f" (required: {', '.join(ck['required'])})" if ck["required"] else ""
    green = f"{ck['passed']} check(s) green{named}"
    texts = {"success": green, "none": "no CI", "pending": "CI running", "failure": "CI failing"}
    return texts[ck["state"]]


def why_text(r: dict[str, Any]) -> str:
    """Why column: always show the Copilot verdict and CI state, then problems."""
    cp, behind = r["gates"]["copilot"], _behind(r)
    bits = []
    if cp["status"] != "n/a" and cp["status"] not in BLOCKING:  # a blocker says it already
        bits.append(f"Copilot {COLOR[cp['verdict']]} {cp['detail']}")
    said = list(unseen_by_copilot(cp.get("after_review") or {}))  # the detail counts them too
    bits.append(_checks_text(r["gates"]["checks"]))
    if behind:
        bits.append(f"behind by {behind} right now")
    return "; ".join([*bits, *r["blockers"], *(w for w in r["warnings"] if w not in said)])


def update_phrase(r: dict[str, Any], base: str) -> str:
    merge = f"update with {base} via a merge commit"
    return {"rebase": f"update with rebase on {base}", "none": "no update"}.get(r["update_method"], merge)


def plan_text(r: dict[str, Any], base: str, *, later: bool) -> str:
    """What will happen to this PR. `later`: PRs before it will have landed."""
    update = update_phrase(r, base) + (" (after the PRs above land)" if later else "")
    updates = r["update_method"] != "none"
    action: str = r["next"]
    if action == "update" or (later and updates and action in ("merge", "wait_checks")):
        return f"{update}, wait for CI, merge"
    if action == "confirm":
        behind = _behind(r)
        needs_update = updates and (later or behind is None or behind > 0)
        return "ASK YOU first (Copilot), then " + (f"{update}, CI, merge" if needs_update else "merge")
    return "wait for CI, merge" if action == "wait_checks" else action


def _author_text(out: dict[str, Any]) -> str:
    author = out["config"]["author"]
    if author == "me":
        return f"only PRs opened by you (@{out['viewer']})"
    return "PRs by anyone" if author == "all" else "PRs by " + ", ".join("@" + x for x in author)


def _copilot_text(out: dict[str, Any]) -> str:
    if out["copilot_mode"] == "off":
        return "ignored in this repo"
    if out["copilot_mode"] == "required":
        used = "required"
    else:
        used = "used in this repo" if out["repo_uses_copilot"] else "not used in this repo, so not checked"
    rule = out["rules"].get("copilot_review")
    if not rule:
        return used
    again = "it re-reviews after every push" if rule["review_on_push"] else "it doesn't re-review after a push"
    return f"{used} (a branch rule has GitHub request it; {again})"


def _update_text(update: str, base: str) -> str:
    button = f"if it's behind `{base}`, GitHub's **Update branch"
    return {
        "rebase": f"{button} → Update with rebase** (set for this repo)",
        "merge": f"{button}** button with its default, **Update with merge commit**",
        "none": "do not update it",
    }[update]


def _falls_back_to_merge(out: dict[str, Any]) -> bool:
    return out["config"]["rebase_fallback"] == "merge" and out.get("merge_method") == "squash"


def _update_notes(out: dict[str, Any]) -> Iterator[str]:
    update = out["config"]["update"]
    if update == "merge" and out.get("merge_method") == "rebase":
        yield (
            "- **Note:** the update adds a merge commit, and GitHub may refuse **Rebase and merge** on a branch"
            ' with merge commits: consider `"update": "rebase"` for this repo.'
        )
    if update == "rebase" and _falls_back_to_merge(out):
        yield (
            f"- **If a rebase can't work:** merge `{out['base']}` into the PR instead. Safe here because the final"
            " merge is a squash: no merge commit reaches the base."
        )
    elif update == "rebase":
        yield "- **If a rebase can't work:** the PR is skipped."


def _enforced(rules: dict[str, Any], base: str) -> str:
    enforced = {
        "required_approvals": f"{rules.get('required_approvals')} approval(s)",
        "code_owner_review": "code-owner approval (only when someone else owns the files changed)",
        "thread_resolution": "all conversations resolved",
        "required_checks": "required checks: " + ", ".join(rules.get("required_checks") or []),
        "strict_up_to_date": f"branch must be up to date with `{base}` before merging",
        "linear_history": "linear history (no merge commits)",
        "merge_queue": "GitHub's own merge queue",
    }
    found = [text for rule, text in enforced.items() if rules.get(rule)]
    if rules.get("allowed_methods") is not None:
        found.append("merge methods allowed: " + (", ".join(rules["allowed_methods"]) or "none in common"))
    if found:
        return "; ".join(found)
    if rules.get("other"):
        return "none that the queue checks itself (the others are below)"
    if rules.get("protection_hidden"):
        return "none that you can read (see the note below)"
    if rules.get("protection_hidden"):
        return "none that you can read (see the note below)"
    return "none (nothing enforced by GitHub, the queue's own gates still apply)"


def _summary(out: dict[str, Any]) -> Iterator[str]:
    queue, excluded = out["queue"], out["excluded"]
    can_go = [r["next"] for r in queue if r["next"] in ACTIONABLE]
    waiting = can_go.count("confirm")
    yield f"## Merge queue: {out['repo']}\n"
    yield (
        f"**{len(queue) + len(excluded)} open PR(s) seen:** {len(can_go) - waiting} can go now,"
        + (f" {waiting} wait for your answer (Copilot)," if waiting else "")
        + f" {len(queue) - len(can_go)} will be skipped, {len(excluded)} out of the queue.\n"
    )


def _settings(out: dict[str, Any]) -> Iterator[str]:
    base, rules = out["base"], out["rules"]
    direct = "a direct merge once everything is green (no auto-merge)"
    yield "### Settings"
    yield (
        f"- **Which PRs:** {_author_text(out)}, targeting the default branch `{base}` only."
        " Release PRs are never touched."
    )
    yield (
        "- **Order:** oldest first, one at a time. The next PR starts only after the previous one is merged or skipped."
    )
    yield f"- **Copilot review:** {_copilot_text(out)}."
    yield (
        f"- **Before merging:** {_update_text(out['config']['update'], base)},"
        " then wait for **all** checks to be green."
    )
    yield from _update_notes(out)
    yield (
        f"- **Merge:** {out['merge_method_note']}, via"
        f" {'GitHub auto-merge' if out.get('merge_mode') == 'auto' else direct}."
    )
    yield f"- **Branch rules found:** {_enforced(rules, base)}."
    if rules.get("other"):
        yield (
            "- **Other branch rules** (GitHub enforces them; the queue doesn't check them itself, a merge they block"
            ' shows up as "not merged"): ' + ", ".join(f"`{x}`" for x in rules["other"]) + "."
        )
    yield from (f"- **Note:** {n}" for n in out["notes"])


def _gates(out: dict[str, Any]) -> Iterator[str]:
    yield "\n### Gates (a PR that fails any of them is skipped, never fixed)"
    yield "1. Ready for review: not a draft, no hold/WIP label or title."
    if out["copilot_mode"] == "required" or out["repo_uses_copilot"]:
        yield "2. Copilot review has arrived (it's never requested for you) and is handled:"
        yield "   - green: every Copilot thread resolved;"
        yield "   - blue: threads resolved, and **you confirm** that the comments after it resolve it (links below);"
        yield "   - yellow: every Copilot thread resolved (no inline threads: same as blue)."
    else:
        yield "2. Copilot: not checked."
    yield '3. Approvals the rules require are there; no outstanding "changes requested".'
    yield "4. No merge conflicts."
    yield "5. After the update, every check is green (a failure is reported, not retried)."


def _plan_table(out: dict[str, Any]) -> Iterator[str]:
    yield "| PR | Title | Plan | Why |"
    yield "|---|---|---|---|"
    later = False
    for r in out["queue"]:
        plan = plan_text(r, out["base"], later=later)
        later = later or r["next"] in ACTIONABLE
        yield _row(f"[#{r['number']}]({r['url']})", r["title"], plan, why_text(r))
    yield from (_row(f"#{e['number']}", e["title"], "not in queue", e["reason"]) for e in out["excluded"])


def _unseen_commits(after_review: dict[str, Any]) -> Iterator[str]:
    new = own_commits(after_review) + after_review.get("hand_merges", 0)
    if after_review.get("rewritten"):
        yield "  - **Note:** the reviewed commit is no longer in the PR: Copilot hasn't seen the code as it is now."
    elif new > 0:
        yield (
            f"  - **Note:** {new} new commit(s) arrived after the review, and Copilot hasn't seen them."
            " Confirming the review also accepts them."
        )


def _questions(asks: list[dict[str, Any]]) -> Iterator[str]:
    if asks:
        yield "\n### Need your answer: are these Copilot reviews resolved?"
    for r in asks:
        review = r["gates"]["copilot"]
        yield f"- **#{r['number']}** {review['verdict']} review: {review.get('review_url')}"
        yield from (f"  - comment by @{c['author']}: {c['url']}" for c in review.get("candidates", []))
        yield from _unseen_commits(review.get("after_review") or {})


def _rebase_risks(out: dict[str, Any]) -> Iterator[str]:
    """Same cause, said once: PRs that can't be rebased for the same reason."""
    by_cause: dict[str, list[int]] = {}
    for r in out["queue"]:
        if r.get("rebase_risk"):
            by_cause.setdefault(r["rebase_risk"]["reason"], []).append(r["number"])
    if by_cause:
        yield "\n### Why some PRs can't be rebased"
    merged_in = "they will be updated by merging the base in instead"
    for reason, numbers in by_cause.items():
        yield (
            f"- {_refs(numbers)}: {reason}. Replaying those commits on top of `{out['base']}` conflicts, so GitHub's"
            f" rebase fails ({merged_in if _falls_back_to_merge(out) else 'they are skipped'})."
        )


def _overlaps(queue: list[dict[str, Any]]) -> Iterator[str]:
    pairs = [(r["number"], n, paths) for r in queue for n, paths in (r.get("overlaps") or {}).items()]
    if pairs:
        yield "\n### PRs touching the same files"
    for number, earlier, paths in pairs:
        more = len(paths) - SHOWN_PATHS
        shown = ", ".join(f"`{x}`" for x in paths[:SHOWN_PATHS]) + (f" and {more} more" if more > 0 else "")
        yield (
            f"- #{number} and #{earlier} both change {shown}: once #{earlier} lands, #{number} may conflict"
            " (it would then be skipped)."
        )


def _stacked(out: dict[str, Any]) -> Iterator[str]:
    stacked = [r for r in out["queue"] if r.get("dependents")]
    if stacked:
        yield "\n### Stacked PRs"
    for r in stacked:
        yield (
            f"- Merging #{r['number']} moves {_refs(r['dependents'])} onto `{out['base']}` (if its branch is deleted on"
            f" merge), still carrying #{r['number']}'s original commits, which can conflict after a squash."
            " They stay out of this run."
        )


def _closing(queue: list[dict[str, Any]], asks: list[dict[str, Any]]) -> str:
    if not any(r["next"] in ACTIONABLE for r in queue):
        return "\nNo PR can go right now: nothing to approve, and nothing will be changed."
    which = ", and say which of the Copilot reviews above are resolved" if asks else ""
    return f"\nReply to go ahead{which}."


def brief_lines(out: dict[str, Any]) -> Iterator[str]:
    """Schematic pre-run briefing: what will happen and under which rules."""
    queue = out["queue"]
    yield from _summary(out)
    yield from _settings(out)
    yield from _gates(out)
    yield "\n### What will happen"
    if not queue and not out["excluded"]:
        yield f"No open PRs in {out['repo']}: nothing to do. Nothing will be changed."
        return
    yield from _plan_table(out)
    asks = [r for r in queue if r["next"] == "confirm"]
    yield from _questions(asks)
    yield from _rebase_risks(out)
    yield from _overlaps(queue)
    yield from _stacked(out)
    yield _closing(queue, asks)
