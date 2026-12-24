"""The Copilot gate: did its review arrive, and has it been handled."""

from __future__ import annotations

import re
from collections.abc import Iterator
from typing import Any

import github
from commits import MergeChecker
from connections import is_merge, login, nodes, truncated, ts

COPILOT_RE = re.compile(r"^(copilot-pull-request-reviewer(\[bot\])?|copilot)$", re.I)
VERDICTS = {
    "green": re.compile(r"approval recommended", re.I),
    "blue": re.compile(r"needs (a )?closer look", re.I),
    "yellow": re.compile(r"(?<!no )changes recommended", re.I),
}
# Verdicts that ask for an answer, when the review left no thread to resolve.
NEEDS_ANSWER = {
    "blue": "blue (Needs a closer look)",
    "yellow": "yellow (Changes recommended) without inline threads",
}

# The statuses that keep a PR out of the run.
BLOCKING = ("pending", "missing", "unhandled")

USE_QUERY = """
query($owner: String!, $name: String!, $cursor: String) {
  repository(owner: $owner, name: $name) {
    open: pullRequests(states: OPEN, first: 100, after: $cursor) { ...Copilot }
    past: pullRequests(states: [MERGED, CLOSED], last: 30, orderBy: {field: UPDATED_AT, direction: ASC}) { ...Copilot }
  }
}
fragment Copilot on PullRequestConnection {
  pageInfo { hasNextPage endCursor }
  nodes {
    reviews(last: 100) { totalCount nodes { author { login } } }
    reviewRequests(first: 20) { nodes { requestedReviewer { ... on Actor { login } } } }
  }
}
"""


def is_copilot(actor: dict[str, Any] | None) -> bool:
    return bool(COPILOT_RE.match(login(actor) or ""))


def is_addressing_author(actor: dict[str, Any] | None, cfg: dict[str, Any]) -> bool:
    """Who can 'answer' a Copilot review: any human, or an allow-listed bot."""
    if not actor or is_copilot(actor):
        return False
    name = (login(actor) or "").lower()
    if actor.get("__typename") == "Bot" or name.endswith("[bot]"):
        return any(name.startswith(b.lower()) for b in cfg["addressing_bots"])
    return True


def copilot_verdict(body: str | None) -> str:
    """green = Approval recommended, blue = Needs a closer look,
    yellow = Changes recommended, none = legacy/no verdict. Earliest phrase wins."""
    matches = {color: phrase.search(body or "") for color, phrase in VERDICTS.items()}
    found = [(m.start(), color) for color, m in matches.items() if m]
    return min(found)[1] if found else "none"


def _requested(pr: dict[str, Any]) -> bool:
    return any(is_copilot(r.get("requestedReviewer")) for r in nodes(pr.get("reviewRequests")))


def _reviewed(pr: dict[str, Any]) -> bool:
    return any(is_copilot(r.get("author")) for r in nodes(pr.get("reviews")))


def repo_uses_copilot(repo: str, prs: list[dict[str, Any]]) -> bool:
    """`prs` are the ones this run reads. They may be few (--pr), so when they
    don't say, the other open PRs and the recent ones do."""
    if any(_reviewed(pr) or _requested(pr) for pr in prs):
        return True
    cursor = None
    while True:
        found = github.graphql(USE_QUERY, repo, cursor=cursor)["repository"]
        others = [pr for group in ("open", "past") for pr in nodes(found[group])]
        # Can't see every review of a PR: assume Copilot is used (fail closed).
        if any(_reviewed(pr) or _requested(pr) or truncated(pr.get("reviews")) for pr in others):
            return True
        page = found["open"]["pageInfo"]
        if not page["hasNextPage"]:
            return False
        cursor = page["endCursor"]


def commits_after_review(
    pr: dict[str, Any], review_oid: str | None, merge_checker: MergeChecker | None = None
) -> dict[str, Any] | None:
    """How many commits the PR got after the commit Copilot reviewed:
    {"commits": n, "merges": m} (merges = merge commits, e.g. main merged in),
    with "hand_merges" when a merge_checker could redo them; {"truncated": True}
    when there are more commits than were read; {"rewritten": True} when that
    commit is no longer in the PR; None when there is nothing to count."""
    commits = [n.get("commit") or {} for n in nodes(pr.get("prCommits"))]
    if not review_oid or not commits:
        return None
    if truncated(pr.get("prCommits")):
        return {"truncated": True}  # can't count them: say so rather than under-report
    oids = [c.get("oid") for c in commits]
    if review_oid not in oids:
        return {"rewritten": True}
    after = commits[oids.index(review_oid) + 1 :]
    merges = [c for c in after if is_merge(c)]
    out = {"commits": len(after), "merges": len(merges)}
    if merge_checker and merges:
        redone = [merge_checker(c["oid"], [p["oid"] for p in nodes(c.get("parents")) if p.get("oid")]) for c in merges]
        out["hand_merges"] = sum(how in ("resolved", "edited") for how in redone)
    return out


def own_commits(after: dict[str, Any]) -> int:
    """Commits that are not merges."""
    return int(after.get("commits", 0) - after.get("merges", 0))


def after_review_text(after: dict[str, Any] | None) -> str:
    if not after:
        return ""
    if after.get("truncated"):
        return "; more than 100 commits: can't count those since the Copilot review"
    if after.get("rewritten"):
        return "; the reviewed commit is no longer in the PR (history rewritten since the review)"
    hand = after.get("hand_merges") or 0
    counted = [
        (own_commits(after), "new commit(s)"),
        (after["merges"] - hand, "merge(s) of the base"),
        (hand, "merge(s) of the base with conflicts resolved by hand (code Copilot hasn't seen)"),
    ]
    parts = [f"{n} {what}" for n, what in counted if n]
    return "; " + " + ".join(parts) + " since the Copilot review" if parts else ""


def unseen_by_copilot(after_review: dict[str, Any]) -> Iterator[str]:
    """The warnings about code pushed after the review."""
    own = own_commits(after_review)
    if own > 0:
        yield f"{own} new commit(s) since the Copilot review: code Copilot hasn't seen"
    if after_review.get("hand_merges"):
        yield (
            f"{after_review['hand_merges']} merge(s) of the base with conflicts resolved by hand since the Copilot"
            " review: code Copilot hasn't seen"
        )


def _no_review(pr: dict[str, Any], *, expected: bool, asked_by_rule: bool) -> dict[str, Any]:
    if _requested(pr):
        return {"status": "pending", "verdict": None, "detail": "Copilot review requested, not arrived yet"}
    if not expected:
        return {"status": "n/a", "verdict": None, "detail": "Copilot not used in this repo"}
    moved = next(iter(nodes(pr.get("timelineItems"))), {})
    usual, why = "repo normally gets one", ""
    if moved.get("previousRefName"):
        why = (
            f"; it was opened against `{moved['previousRefName']}` and moved to `{moved.get('currentRefName')}`"
            " later (when the PR it was stacked on merged), so a rule that requests Copilot on new PRs"
            " never fired for it"
        )
    elif asked_by_rule:
        usual = (
            "a branch rule should have requested it, but it never started on this PR: e.g. it was opened as a"
            " draft, or before the rule existed"
        )
    detail = f"no Copilot review and none requested ({usual}){why}; request it yourself if you want it"
    return {"status": "missing", "verdict": None, "detail": detail}


def _copilot_threads(pr: dict[str, Any]) -> list[dict[str, Any]]:
    threads = [{**t, "comments": nodes(t.get("comments"))} for t in nodes(pr.get("reviewThreads"))]
    return [t for t in threads if t["comments"] and is_copilot(t["comments"][0].get("author"))]


def _posted(pr: dict[str, Any], threads: list[dict[str, Any]]) -> Iterator[tuple[dict[str, Any], str | None]]:
    """Everything said on the PR with the time it was said: comments, reviews
    with a text, replies in Copilot's threads."""
    yield from ((c, c.get("createdAt")) for c in nodes(pr.get("comments")))
    yield from ((r, r.get("submittedAt")) for r in nodes(pr.get("reviews")) if (r.get("body") or "").strip())
    yield from ((c, c.get("createdAt")) for t in threads for c in t["comments"][1:])


def _candidates(
    pr: dict[str, Any], threads: list[dict[str, Any]], review: dict[str, Any], cfg: dict[str, Any]
) -> list[dict[str, Any]]:
    """Comments by people (or allow-listed agent bots) posted after the review:
    candidates for "someone answered it". Never assumed to be an answer."""
    since = ts(review.get("submittedAt"))
    found = [
        {"url": item.get("url"), "author": login(item.get("author")), "at": at}
        for item, at in _posted(pr, threads)
        if is_addressing_author(item.get("author"), cfg) and ts(at) > since
    ]
    return sorted(found, key=lambda c: ts(c["at"]))


def _judge(
    review: dict[str, Any],
    verdict: str,
    threads: list[dict[str, Any]],
    candidates: list[dict[str, Any]],
    confirmed: str | None,
) -> dict[str, Any]:
    label = "no verdict" if verdict == "none" else verdict
    unresolved = sum(not t.get("isResolved") for t in threads)
    if unresolved:
        return {"status": "unhandled", "detail": f"{label}: {unresolved} unresolved Copilot thread(s)"}
    has_threads = any((t["comments"][0].get("pullRequestReview") or {}).get("id") == review.get("id") for t in threads)
    if verdict not in NEEDS_ANSWER or (verdict == "yellow" and has_threads):
        return {"status": "ok", "detail": f"{label}, handled"}
    what = NEEDS_ANSWER[verdict]
    if not candidates:
        return {"status": "unhandled", "detail": f"{what}: nobody has commented since the review"}
    if confirmed and confirmed == review.get("id"):
        return {"status": "ok", "detail": f"{label}, confirmed resolved by the user"}
    detail = f"{what}: {len(candidates)} comment(s) since the review; only the user can say whether they resolve it"
    if confirmed:
        detail += " (a newer Copilot review arrived since your confirmation)"
    return {"status": "confirm", "candidates": candidates, "detail": detail}


def eval_copilot(pr: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any]:
    """Returns {status: ok|pending|missing|unhandled|confirm|n/a, verdict, detail, ...}.

    `confirm` means: the verdict needs an answer (blue, or yellow without inline
    threads), and there ARE comments after the review, but whether they really
    resolve it is a human judgement. The result carries the review link, its
    `review_id` and the candidate comment links so the user can be asked.
    `confirmed` in ctx has the review_id the user said yes to: it only counts while
    that is still the latest Copilot review (a newer review needs a new answer)."""
    mode = ctx["cfg"]["copilot"]
    if mode == "off":
        return {"status": "n/a", "verdict": None, "detail": "Copilot gate disabled"}
    reviews = [r for r in nodes(pr.get("reviews")) if is_copilot(r.get("author"))]
    if not reviews:
        return _no_review(
            pr,
            expected=mode == "required" or ctx["repo_uses_copilot"],
            asked_by_rule=bool(ctx["rules"].get("copilot_review")),
        )
    latest = sorted(reviews, key=lambda r: ts(r.get("submittedAt")))[-1]
    verdict = copilot_verdict(latest.get("body"))
    if _requested(pr):
        return {"status": "pending", "verdict": verdict, "detail": "Copilot re-review requested, not arrived yet"}
    threads = _copilot_threads(pr)
    confirmed = ctx.get("confirmed", {}).get(pr["number"])
    judged = _judge(latest, verdict, threads, _candidates(pr, threads, latest, ctx["cfg"]), confirmed)
    after = commits_after_review(pr, (latest.get("commit") or {}).get("oid"), ctx.get("merge_checker"))
    judged["detail"] += after_review_text(after)
    review = {"verdict": verdict, "review_url": latest.get("url"), "review_id": latest.get("id"), "after_review": after}
    return {**review, **judged}
