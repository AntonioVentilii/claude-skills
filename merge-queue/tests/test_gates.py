"""Every gate for one pull request, and what comes next for it."""

import unittest

from context import briefing, gates, settings
from support import (
    BLUE,
    BOB,
    GREEN,
    ME,
    YELLOW,
    carried,
    check_run,
    comment,
    commit,
    conn,
    ctx,
    head_checks,
    pr,
    pr_commits,
    review,
    reviewed,
    thread,
)


class NextStep(unittest.TestCase):
    def test_happy_path_merges(self) -> None:
        r = gates.evaluate_pr(reviewed(), ctx())
        self.assertEqual(r["next"], "merge", r)

    def test_behind_updates(self) -> None:
        r = gates.evaluate_pr(reviewed(), ctx(behind={1: 3}))
        self.assertEqual(r["next"], "update")

    def test_behind_for_github_is_behind(self) -> None:
        self.assertEqual(gates.evaluate_pr(reviewed(mergeStateStatus="BEHIND"), ctx())["next"], "update")

    def test_update_none_skips_rebase(self) -> None:
        c = ctx({"update": "none"}, behind={1: 3})
        self.assertEqual(gates.evaluate_pr(reviewed(), c)["next"], "merge")

    def test_ci_failing_and_pending(self) -> None:
        failing = head_checks(conn(check_run("FAILURE")))
        r = gates.evaluate_pr(reviewed(commits=failing), ctx())
        self.assertEqual(r["next"], "skip")
        vercel = {"__typename": "StatusContext", "context": "vercel", "state": "SUCCESS"}
        pending = head_checks(conn(check_run(None), vercel))
        self.assertEqual(gates.evaluate_pr(reviewed(commits=pending), ctx())["next"], "wait_checks")

    def test_the_user_is_asked_only_when_the_answer_can_matter(self) -> None:
        asked = {"reviews": conn(review(BLUE)), "comments": conn(comment())}
        red = pr(**asked, commits=head_checks(conn(check_run("FAILURE"))))
        self.assertEqual(gates.evaluate_pr(red, ctx())["next"], "skip")
        self.assertEqual(gates.evaluate_pr(pr(**asked), ctx(behind={1: None}))["next"], "skip")
        fork = pr(**asked, isCrossRepository=True, maintainerCanModify=False)
        self.assertEqual(gates.evaluate_pr(fork, ctx(behind={1: 2}))["next"], "skip")
        # an update runs CI again, so a red one is no reason to skip yet
        self.assertEqual(gates.evaluate_pr(red, ctx(behind={1: 2}))["next"], "confirm")

    def test_blue_confirm_flow(self) -> None:
        p = pr(reviews=conn(review(BLUE)), comments=conn(comment(ME)))
        self.assertEqual(gates.evaluate_pr(p, ctx())["next"], "confirm")
        self.assertEqual(gates.evaluate_pr(p, ctx(confirmed={1: "R1"}))["next"], "merge")
        # other blockers win: no point asking about a PR that is skipped anyway
        self.assertEqual(gates.evaluate_pr({**p, "isDraft": True}, ctx())["next"], "skip")

    def test_failed_compare_is_not_an_update(self) -> None:
        c = ctx(behind={1: None})
        r = gates.evaluate_pr(reviewed(), c)
        self.assertEqual(r["next"], "skip")
        self.assertIn("can't tell whether it is up to date", " ".join(r["blockers"]))
        c = ctx({"update": "none"}, behind={1: None})
        self.assertEqual(gates.evaluate_pr(reviewed(), c)["next"], "skip")

    def test_default_is_merge_commit(self) -> None:
        self.assertEqual(settings.DEFAULTS["update"], "merge")
        r = gates.evaluate_pr(reviewed(), ctx(behind={1: 2}))
        self.assertEqual((r["next"], r["update_method"]), ("update", "merge"))


class OutOfTheQueue(unittest.TestCase):
    def test_draft_and_author_and_release(self) -> None:
        self.assertEqual(gates.evaluate_pr(pr(isDraft=True), ctx(repo_uses_copilot=False))["next"], "skip")
        self.assertEqual(gates.evaluate_pr(pr(author=BOB), ctx())["next"], "excluded")
        c = ctx({"author": "all"}, repo_uses_copilot=False)
        self.assertEqual(gates.evaluate_pr(pr(author=BOB), c)["next"], "merge")
        self.assertEqual(gates.evaluate_pr(pr(headRefName="release-please--branches--main"), ctx())["next"], "excluded")
        self.assertEqual(gates.evaluate_pr(pr(title="chore(main): release 1.4.0"), ctx())["next"], "excluded")
        self.assertEqual(gates.evaluate_pr(pr(title="chore: version packages"), ctx())["next"], "excluded")
        self.assertEqual(gates.evaluate_pr(pr(baseRefName="feat/base"), ctx())["next"], "excluded")

    def test_a_release_label_and_a_closed_pr(self) -> None:
        r = gates.evaluate_pr(reviewed(labels=conn({"name": "autorelease: pending"})), ctx())
        self.assertIn("release label", r["excluded"])
        self.assertEqual(gates.evaluate_pr(reviewed(state="CLOSED"), ctx())["excluded"], "not open (CLOSED)")

    def test_a_list_of_authors(self) -> None:
        self.assertIsNone(gates.exclusion(pr(author=BOB), ctx({"author": ["Bob"]})))
        self.assertEqual(gates.exclusion(pr(), ctx({"author": ["bob"]})), "author @antonio not in filter")
        self.assertIsNone(gates.exclusion(pr(), ctx({"author": ["bob"]}, explicit=True)))

    def test_release_heuristics_do_not_overmatch(self) -> None:
        for t in ("feat: release notes page", "fix: releases list sorting", "docs: how we release"):
            self.assertIsNone(gates.is_release_pr(pr(title=t), settings.DEFAULTS), t)

    def test_only_default_branch_even_when_explicit(self) -> None:
        r = gates.evaluate_pr(reviewed(baseRefName="develop"), ctx(explicit=True))
        self.assertEqual(r["next"], "excluded")
        self.assertIn("default branch", r["excluded"])


class Blockers(unittest.TestCase):
    def test_approval_required(self) -> None:
        r = gates.evaluate_pr(reviewed(reviewDecision="REVIEW_REQUIRED"), ctx(rules={"required_approvals": 1}))
        self.assertEqual(r["next"], "skip")
        self.assertIn("requires 1 approving", " ".join(r["blockers"]))

    def test_changes_requested_by_human_blocks_even_if_not_enforced(self) -> None:
        r = gates.evaluate_pr(
            pr(reviews=conn(review(GREEN), review("pls fix", author=BOB, state="CHANGES_REQUESTED", rid="R9"))), ctx()
        )
        self.assertEqual(r["next"], "skip")
        self.assertIn("@bob", " ".join(r["blockers"]))

    def test_conflicts_and_hold_label(self) -> None:
        self.assertEqual(gates.evaluate_pr(reviewed(mergeable="CONFLICTING"), ctx())["next"], "skip")
        r = gates.evaluate_pr(reviewed(labels=conn({"name": "do-not-merge"})), ctx())
        self.assertEqual(r["next"], "skip")

    def test_a_title_that_says_not_yet(self) -> None:
        for title in ("[WIP] feat: thing", "do not merge: thing"):
            r = gates.evaluate_pr(reviewed(title=title), ctx())
            self.assertEqual((r["next"], r["blockers"]), ("skip", ["title marks it WIP / do-not-merge"]), title)

    def test_missing_copilot_is_reported_not_requested(self) -> None:
        r = gates.evaluate_pr(pr(), ctx())
        self.assertEqual(r["next"], "skip")
        self.assertIn("none requested", " ".join(r["blockers"]))

    def test_missing_copilot_despite_the_rule(self) -> None:
        c = ctx(rules={"required_approvals": 0, "copilot_review": {"review_on_push": False, "review_drafts": False}})
        r = gates.evaluate_pr(pr(number=600), c)
        self.assertIn(
            "a branch rule should have requested it, but it never started on this PR", " ".join(r["blockers"])
        )
        # without the rule the old wording stays
        r = gates.evaluate_pr(pr(number=600), ctx())
        self.assertIn("(repo normally gets one)", " ".join(r["blockers"]))

    def test_changes_requested_decision_blocks_without_review_node(self) -> None:
        r = gates.evaluate_pr(reviewed(reviewDecision="CHANGES_REQUESTED"), ctx())
        self.assertEqual(r["next"], "skip")
        self.assertIn("changes requested", " ".join(r["blockers"]))

    def test_unknown_mergeable_does_not_pass(self) -> None:
        r = gates.evaluate_pr(reviewed(mergeable="UNKNOWN"), ctx())
        self.assertEqual(r["next"], "skip")
        self.assertIn("UNKNOWN", " ".join(r["blockers"]))

    def test_truncated_labels_or_threads_block(self) -> None:
        many = {"totalCount": 101, "nodes": [{"name": "x"}] * 100}
        self.assertEqual(gates.evaluate_pr(reviewed(labels=many), ctx())["next"], "skip")
        threads = {"totalCount": 120, "nodes": []}
        self.assertEqual(gates.evaluate_pr(reviewed(reviewThreads=threads), ctx())["next"], "skip")


class Conversations(unittest.TestCase):
    def test_an_open_thread_blocks_only_when_the_rules_say_so(self) -> None:
        open_thread = {"isResolved": False, "comments": conn(comment(BOB))}
        p = reviewed(reviewThreads=conn(open_thread))
        r = gates.evaluate_pr(p, ctx(rules={"required_approvals": 0, "thread_resolution": True}))
        self.assertEqual(r["next"], "skip")
        self.assertIn("conversation resolution required", r["blockers"][0])
        r = gates.evaluate_pr(p, ctx())
        self.assertEqual((r["next"], r["blockers"]), ("merge", []))
        self.assertEqual(r["warnings"], ["1 unresolved non-Copilot review thread(s)"])


class Forks(unittest.TestCase):
    def test_a_fork_nobody_can_update_is_skipped_only_when_behind(self) -> None:
        p = reviewed(isCrossRepository=True, maintainerCanModify=False)
        self.assertEqual(gates.evaluate_pr(p, ctx())["next"], "merge")
        r = gates.evaluate_pr(p, ctx(behind={1: 2}))
        self.assertEqual(r["next"], "skip")
        self.assertIn("branch cannot be updated (fork)", r["blockers"][0])


class Warnings(unittest.TestCase):
    def test_hand_merges_after_review_are_a_warning(self) -> None:
        rv = {**review(GREEN), "commit": {"oid": "c1"}}
        commits = pr_commits(commit("c1", "c0"), commit("r1", "c1", "m"))
        c = ctx(behind={665: 0}, merge_checker=lambda *_: "resolved")
        r = gates.evaluate_pr(pr(number=665, reviews=conn(rv), prCommits=commits), c)
        self.assertIn("conflicts resolved by hand since the Copilot review", " ".join(r["warnings"]))
        self.assertEqual(briefing.why_text(r).count("resolved by hand"), 1)  # said once in the table

    def test_commits_since_review_are_a_warning_said_once(self) -> None:
        rv = {**review(YELLOW), "commit": {"oid": "c1"}}
        commits = pr_commits(commit("c1", "c0"), commit("c2", "c1"))
        p = pr(number=598, reviews=conn(rv), reviewThreads=conn(thread(resolved=True)), prCommits=commits)
        r = gates.evaluate_pr(p, ctx(behind={598: 0}))
        self.assertIn("1 new commit(s) since the Copilot review", " ".join(r["warnings"]))
        self.assertEqual(briefing.why_text(r).count("since the Copilot review"), 1)


class RebaseRisk(unittest.TestCase):
    def test_rebase_risk_detection(self) -> None:
        self.assertIsNone(gates.rebase_risk(pr()))
        self.assertIsNone(gates.rebase_risk(pr(number=7, prCommits=carried(7))))  # its own PR doesn't count
        r = gates.rebase_risk(pr(number=102, prCommits=carried(100)))
        self.assertEqual(r["merged_prs"], [100])
        self.assertEqual(gates.rebase_risk(pr(prCommits=pr_commits(commit("own", "p", "m"))))["merge_commits"], 1)

    def test_predicted_conflict_switches_to_merge_update(self) -> None:
        c = ctx({"update": "rebase"}, behind={102: 3}, merge_method="squash")
        r = gates.evaluate_pr(reviewed(number=102, prCommits=carried(100)), c)
        self.assertEqual((r["next"], r["update_method"]), ("update", "merge"))
        self.assertIn("#100", r["rebase_risk"]["reason"])

    def test_no_fallback_without_squash_or_when_disabled(self) -> None:
        p = reviewed(number=102, prCommits=carried(100))
        r = gates.evaluate_pr(p, ctx({"update": "rebase"}, behind={102: 3}, merge_method="rebase"))
        self.assertEqual(r["next"], "skip")
        self.assertIn("rebase would conflict", " ".join(r["blockers"]))
        c = ctx({"update": "rebase", "rebase_fallback": "skip"}, behind={102: 3}, merge_method="squash")
        self.assertEqual(gates.evaluate_pr(p, c)["next"], "skip")

    def test_carried_commits_dont_matter_for_merge_update(self) -> None:
        # Only a rebase replays commits: the merge-commit update just merges main in.
        r = gates.evaluate_pr(reviewed(prCommits=carried(100)), ctx(behind={1: 2}))
        self.assertNotIn("rebase_risk", r)
        self.assertEqual(r["update_method"], "merge")

    def test_commits_it_cannot_see_are_a_risk(self) -> None:
        one = commit("c1", "p")
        self.assertTrue(gates.rebase_risk(pr(prCommits={"totalCount": 150, "nodes": [one]}))["unknown"])
        crowded = {"commit": {**one["commit"], "associatedPullRequests": {"totalCount": 9, "nodes": []}}}
        self.assertTrue(gates.rebase_risk(pr(prCommits=pr_commits(crowded)))["unknown"])
