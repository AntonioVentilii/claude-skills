"""The Copilot gate: verdicts, answers, and commits pushed after the review."""

import unittest
from unittest import mock

from context import copilot, github
from support import (
    BLUE,
    BOB,
    CLAUDE,
    CODECOV,
    CP,
    GREEN,
    ME,
    YELLOW,
    Json,
    comment,
    commit,
    conn,
    ctx,
    pr,
    pr_commits,
    review,
    reviewed,
    thread,
)


class Verdict(unittest.TestCase):
    def test_colors(self) -> None:
        self.assertEqual(copilot.copilot_verdict(GREEN), "green")
        self.assertEqual(copilot.copilot_verdict(BLUE), "blue")
        self.assertEqual(copilot.copilot_verdict(YELLOW), "yellow")
        self.assertEqual(copilot.copilot_verdict("Copilot reviewed 3 out of 3 changed files"), "none")
        self.assertEqual(copilot.copilot_verdict("Approval recommended. No changes recommended."), "green")


class Gate(unittest.TestCase):
    def ev(self, p: Json, mode: str = "auto", *, uses: bool = True, confirmed: str | None = None) -> Json:
        given = ctx({"copilot": mode}, repo_uses_copilot=uses, confirmed={p["number"]: confirmed})
        gate: Json = copilot.eval_copilot(p, given)
        return gate

    def test_green_clean(self) -> None:
        self.assertEqual(self.ev(reviewed())["status"], "ok")

    def test_green_with_unresolved_thread(self) -> None:
        r = self.ev(reviewed(reviewThreads=conn(thread(resolved=False))))
        self.assertEqual(r["status"], "unhandled")

    def test_blue_without_comment_is_unhandled(self) -> None:
        self.assertEqual(self.ev(pr(reviews=conn(review(BLUE))))["status"], "unhandled")

    def test_blue_with_comment_asks_user_with_links(self) -> None:
        c = comment()
        p = pr(reviews=conn({**review(BLUE), "url": "https://x/r1"}), comments=conn(c))
        r = self.ev(p)
        self.assertEqual(r["status"], "confirm")
        self.assertEqual(r["review_url"], "https://x/r1")
        self.assertEqual([x["url"] for x in r["candidates"]], ["https://x/c1"])
        self.assertEqual(r["review_id"], "R1")
        self.assertEqual(self.ev(p, confirmed="R1")["status"], "ok")

    def test_blue_answer_before_review_does_not_count(self) -> None:
        p = pr(reviews=conn(review(BLUE)), comments=conn(comment(at="2026-11-01T09:00:00Z")))
        self.assertEqual(self.ev(p)["status"], "unhandled")

    def test_blue_ci_bot_comment_does_not_count_but_claude_does(self) -> None:
        p = pr(reviews=conn(review(BLUE)), comments=conn(comment(CODECOV)))
        self.assertEqual(self.ev(p)["status"], "unhandled")
        p = pr(reviews=conn(review(BLUE)), comments=conn(comment(CLAUDE)))
        self.assertEqual(self.ev(p)["status"], "confirm")

    def test_yellow_threads_must_be_resolved(self) -> None:
        p = pr(reviews=conn(review(YELLOW)), reviewThreads=conn(thread(resolved=True), thread(resolved=False)))
        self.assertEqual(self.ev(p)["status"], "unhandled")
        p = pr(reviews=conn(review(YELLOW)), reviewThreads=conn(thread(resolved=True), thread(resolved=True)))
        self.assertEqual(self.ev(p)["status"], "ok")

    def test_yellow_without_threads_needs_answer(self) -> None:
        self.assertEqual(self.ev(pr(reviews=conn(review(YELLOW))))["status"], "unhandled")
        p = pr(reviews=conn(review(YELLOW)), comments=conn(comment(ME)))
        self.assertEqual(self.ev(p)["status"], "confirm")

    def test_blue_with_unresolved_thread_does_not_ask(self) -> None:
        p = pr(reviews=conn(review(BLUE)), reviewThreads=conn(thread(resolved=False)), comments=conn(comment(ME)))
        self.assertEqual(self.ev(p)["status"], "unhandled")

    def test_latest_review_wins(self) -> None:
        p = pr(reviews=conn(review(BLUE, rid="R1"), review(GREEN, at="2026-11-02T10:00:00Z", rid="R2")))
        r = self.ev(p)
        self.assertEqual((r["status"], r["verdict"]), ("ok", "green"))

    def test_pending_and_missing(self) -> None:
        req = conn({"requestedReviewer": {"__typename": "Bot", "login": "copilot-pull-request-reviewer"}})
        self.assertEqual(self.ev(pr(reviewRequests=req))["status"], "pending")
        self.assertEqual(self.ev(pr())["status"], "missing")
        self.assertEqual(self.ev(pr(), uses=False)["status"], "n/a")
        self.assertEqual(self.ev(pr(), mode="required", uses=False)["status"], "missing")
        self.assertEqual(self.ev(pr(), mode="off")["status"], "n/a")

    def test_confirmation_is_bound_to_the_review(self) -> None:
        old = review(BLUE, at="2026-11-01T10:00:00Z", rid="R1")
        new = review(BLUE, at="2026-11-02T10:00:00Z", rid="R2")
        p = pr(reviews=conn(old, new), comments=conn(comment(at="2026-11-03T11:00:00Z")))
        # confirmed R1, but R2 is now the latest: ask again
        cp = self.ev(p, confirmed="R1")
        self.assertEqual(cp["status"], "confirm")
        self.assertIn("newer Copilot review arrived", cp["detail"])
        self.assertEqual(self.ev(p, confirmed="R2")["status"], "ok")

    def test_retargeted_pr_explains_missing_copilot(self) -> None:
        moved = conn({"previousRefName": "av/base", "currentRefName": "main"})
        cp = self.ev(pr(timelineItems=moved))
        self.assertEqual(cp["status"], "missing")
        self.assertIn("opened against `av/base` and moved to `main`", cp["detail"])

    def test_a_re_review_on_its_way_is_waited_for(self) -> None:
        p = reviewed(reviewRequests=conn({"requestedReviewer": CP}))
        self.assertEqual(self.ev(p)["status"], "pending")
        self.assertEqual(self.ev(p)["verdict"], "green")


class AfterTheReview(unittest.TestCase):
    def test_more_commits_than_were_read_cannot_be_counted(self) -> None:
        many = {"totalCount": 150, "nodes": [commit("c1", "p")]}
        after = copilot.commits_after_review(pr(prCommits=many), "c1")
        self.assertEqual(after, {"truncated": True})
        self.assertIn("more than 100 commits", copilot.after_review_text(after))

    def test_commits_after_copilot_review(self) -> None:
        rv = {**review(YELLOW), "commit": {"oid": "c1"}}
        commits = pr_commits(commit("c1", "p"), commit("c2", "p"), commit("c3", "p", "m"), commit("c4", "p"))
        p = pr(reviews=conn(rv), reviewThreads=conn(thread(resolved=True)), prCommits=commits)
        cp = copilot.eval_copilot(p, ctx())
        self.assertEqual(cp["status"], "ok")
        self.assertEqual(cp["after_review"], {"commits": 3, "merges": 1})
        self.assertIn("2 new commit(s) + 1 merge(s) of the base since the Copilot review", cp["detail"])
        gone = pr(
            reviews=conn({**rv, "commit": {"oid": "zz"}}), reviewThreads=conn(thread(resolved=True)), prCommits=commits
        )
        self.assertIn("history rewritten", copilot.eval_copilot(gone, ctx())["detail"])

    def test_hand_resolved_merge_after_copilot_review_is_flagged(self) -> None:
        commits = pr_commits(commit("c1", "c0"), commit("r1", "c1", "m"))
        ar = copilot.commits_after_review(pr(prCommits=commits), "c1", merge_checker=lambda s, p: "resolved")
        self.assertEqual(ar, {"commits": 1, "merges": 1, "hand_merges": 1})
        self.assertIn("conflicts resolved by hand", copilot.after_review_text(ar))


class Detection(unittest.TestCase):
    def uses(self, read: Json, *, opened: Json | None = None, past: Json | None = None) -> bool:
        """`read` is the PR of this run; the others are open (on the second page
        of them), or merged before."""

        def answer(_query: str, _repo: str, *, cursor: str | None) -> Json:
            page = {None: (pr(), True), "next": (opened or pr(), False)}[cursor]
            more = {"pageInfo": {"hasNextPage": page[1], "endCursor": "next"}}
            return {"repository": {"open": {**conn(page[0]), **more}, "past": conn(past or pr())}}

        with mock.patch.object(github, "graphql", side_effect=answer):
            return bool(copilot.repo_uses_copilot("o/r", [read]))

    def test_every_pr_of_the_repository_counts_whatever_this_run_reads(self) -> None:
        requested = pr(reviewRequests=conn({"requestedReviewer": CP}))
        self.assertFalse(self.uses(pr()))
        self.assertTrue(self.uses(reviewed()))
        self.assertTrue(self.uses(pr(), opened=reviewed()))
        self.assertTrue(self.uses(pr(), opened=requested))
        self.assertTrue(self.uses(pr(), past=reviewed()))

    def test_reviews_that_cannot_all_be_read_count_as_used(self) -> None:
        self.assertTrue(self.uses(pr(), past=pr(reviews={"totalCount": 150, "nodes": [{"author": BOB}]})))

    def test_not_being_able_to_look_is_an_error(self) -> None:
        with (
            mock.patch.object(github, "graphql", side_effect=github.GhError("HTTP 502")),
            self.assertRaises(github.GhError),
        ):
            copilot.repo_uses_copilot("o/r", [pr()])
