"""The text of the briefing."""

import unittest
from unittest import mock

from context import briefing, copilot, gates, rules
from support import (
    BLUE,
    BOB,
    YELLOW,
    Json,
    carried,
    comment,
    commit,
    conn,
    ctx,
    pr,
    pr_commits,
    review,
    reviewed,
    row,
    run_status,
    status_json,
    thread,
)


def stacked_queue() -> list[Json]:
    return [
        pr(number=100, headRefName="av/base", reviews=conn(review(YELLOW)), reviewThreads=conn(thread(resolved=True))),
        reviewed(number=101, baseRefName="av/base", headRefName="av/stacked"),
        reviewed(number=105, headRefName="av/other"),
    ]


def carrying_queue() -> list[Json]:
    """Two PRs still carry the commits of #100, already squash-merged."""
    return [reviewed(number=101), *(reviewed(number=n, prCommits=carried(100)) for n in (102, 103))]


BLUE_WITH_LATE_COMMIT = pr(
    number=655,
    reviews=conn({**review(BLUE), "commit": {"oid": "c1"}, "url": "https://x/r"}),
    prCommits=pr_commits(commit("c1", "p"), commit("m1", "p", "m"), commit("m2", "p", "m"), commit("fix", "p")),
    comments=conn(comment()),
)


class Sections(unittest.TestCase):
    def test_renders(self) -> None:
        p = pr(reviews=conn({**review(BLUE), "url": "https://x/r1"}), comments=conn(comment()))
        res = gates.evaluate_pr(p, ctx())
        out = {
            "repo": "o/r",
            "viewer": "antonio",
            "base": "main",
            "auto_merge_allowed": False,
            "merge_method_note": "squash (preferred)",
            "copilot_mode": "auto",
            "repo_uses_copilot": True,
            "config": {"author": "me", "update": "rebase", "rebase_fallback": "merge"},
            "rules": {"required_approvals": 1},
            "notes": [],
            "queue": [res],
            "excluded": [{"number": 2, "title": "chore: release 1.0.0", "reason": "release PR"}],
        }
        text = "\n".join(briefing.brief_lines(out))
        for needle in (
            "only PRs opened by you (@antonio)",
            "default branch `main`",
            "https://x/r1",
            "https://x/c1",
            "ASK YOU first",
            "1 approval(s)",
            "never requested",
            "not in queue",
        ):
            self.assertIn(needle, text)

    def test_brief_plan_why_and_closing_line(self) -> None:
        text = run_status(stacked_queue(), fmt="brief")
        row105 = row(text, 105)
        self.assertIn("after the PRs above land", row105)
        row100 = row(text, 100)
        self.assertIn("🟡", row100)
        self.assertIn("1 check(s) green", row100)
        self.assertTrue(text.rstrip().endswith("Reply to go ahead."), text[-200:])
        self.assertIn("only when someone else owns the files", text)

    def test_strict_rule_is_named(self) -> None:
        payload = [
            {
                "type": "required_status_checks",
                "parameters": {
                    "strict_required_status_checks_policy": True,
                    "required_status_checks": [{"context": "checks-pass"}],
                },
            }
        ]
        text = run_status([reviewed()], fmt="brief", rules=payload)
        self.assertIn("branch must be up to date with `main` before merging", text)

    def test_rules_the_queue_does_not_check_are_not_called_none(self) -> None:
        other: Json = {"type": "code_quality", "parameters": {}}
        linear: Json = {"type": "required_linear_history"}
        text = run_status([reviewed()], fmt="brief", rules=[other])
        self.assertNotIn("nothing enforced", text)
        self.assertIn("none that the queue checks itself", text)
        self.assertIn("rules found:** linear history", run_status([reviewed()], fmt="brief", rules=[linear]))
        self.assertIn("nothing enforced", run_status([reviewed()], fmt="brief", rules=[]))

    def test_rules_the_user_cannot_read_are_not_called_none(self) -> None:
        with mock.patch.object(rules, "NO_PROTECTION", ()):
            text = run_status([reviewed()], fmt="brief", rules=[])
        self.assertNotIn("nothing enforced", text)
        self.assertIn("only an admin can read the classic protection of `main`", text)

    def test_two_rulesets_without_a_common_method_allow_none(self) -> None:
        clash: list[Json] = [
            {"type": "pull_request", "parameters": {"allowed_merge_methods": [m]}} for m in ("squash", "rebase")
        ]
        self.assertIn("none in common", run_status([reviewed()], fmt="brief", rules=clash))
        self.assertEqual(status_json([reviewed()], rules=clash)["queue"][0]["next"], "skip")

    def test_brief_names_the_button(self) -> None:
        p = [reviewed(number=101), reviewed(number=102, prCommits=carried(100))]
        text = run_status(p, fmt="brief")
        self.assertIn("Update branch", text)
        self.assertIn("Update with merge commit", text)
        self.assertNotIn("Why some PRs can't be rebased", text)
        self.assertNotIn("If a rebase can't work", text)
        out = status_json(p)
        self.assertEqual({r["update_method"] for r in out["queue"]}, {"merge"})

    def test_common_cause_said_once(self) -> None:
        text = run_status(carrying_queue(), fmt="brief", cfg={"update": "rebase"})
        self.assertEqual(text.count("carries the original commits of #100"), 1)
        self.assertIn("#102, #103: carries the original commits of #100", text)
        self.assertIn("If a rebase can't work", text)


class Counts(unittest.TestCase):
    def test_empty_repo_says_nothing_to_do(self) -> None:
        text = run_status([], fmt="brief")
        self.assertIn("0 open PR(s) seen", text)
        self.assertIn("nothing to do", text)
        self.assertNotIn("Reply to go ahead", text)
        self.assertNotIn("| PR | Title |", text)

    def test_only_skipped_or_excluded_needs_no_go(self) -> None:
        p = [pr(number=652), pr(number=653, author=BOB)]  # no Copilot review; other author
        text = run_status(p, fmt="brief")
        self.assertIn("2 open PR(s) seen:** 0 can go now, 1 will be skipped, 1 out of the queue", text)
        self.assertIn("No PR can go right now", text)
        self.assertNotIn("Reply to go ahead", text)

    def test_counts_and_go_line_when_something_can_go(self) -> None:
        text = run_status([reviewed(number=1)], fmt="brief")
        self.assertIn("1 open PR(s) seen:** 1 can go now, 0 will be skipped, 0 out of the queue", text)
        self.assertTrue(text.rstrip().endswith("Reply to go ahead."))

    def test_counts_separate_prs_waiting_for_an_answer(self) -> None:
        blue = pr(number=656, reviews=conn(review(BLUE)), comments=conn(comment()))
        text = run_status([reviewed(number=652), blue], fmt="brief")
        self.assertIn("1 can go now, 1 wait for your answer (Copilot), 0 will be skipped", text)


class Cells(unittest.TestCase):
    def test_later_prs_say_after_the_ones_above_even_when_behind(self) -> None:
        r = gates.evaluate_pr(reviewed(number=103), ctx(behind={103: 2}))
        self.assertIn("after the PRs above land", briefing.plan_text(r, "main", later=True))
        self.assertNotIn("after the PRs above land", briefing.plan_text(r, "main", later=False))

    def test_behind_count_is_labelled_as_a_snapshot(self) -> None:
        r = gates.evaluate_pr(reviewed(), ctx(behind={1: 1}))
        self.assertIn("behind by 1 right now", briefing.why_text(r))

    def test_confirm_shows_commits_copilot_never_saw(self) -> None:
        cp = copilot.eval_copilot(BLUE_WITH_LATE_COMMIT, ctx())
        self.assertEqual(cp["status"], "confirm")
        self.assertIn("1 new commit(s) + 2 merge(s) of the base since the Copilot review", cp["detail"])
        text = run_status([BLUE_WITH_LATE_COMMIT], fmt="brief")
        self.assertIn("1 new commit(s) arrived after the review, and Copilot hasn't seen them", text)

    def test_skipped_row_says_it_once(self) -> None:
        r = gates.evaluate_pr(pr(number=652), ctx())  # no Copilot review, none requested
        self.assertEqual(r["next"], "skip")
        self.assertEqual(briefing.why_text(r).count("none requested"), 1)

    def test_commits_after_a_blocking_review_are_said_once(self) -> None:
        r = gates.evaluate_pr({**BLUE_WITH_LATE_COMMIT, "comments": conn()}, ctx(behind={655: 0}))
        self.assertEqual(r["next"], "skip")
        self.assertEqual(briefing.why_text(r).count("1 new commit(s)"), 1)

    def test_a_review_without_a_verdict_is_said_once(self) -> None:
        r = gates.evaluate_pr(reviewed("Reviewed 3 of 3 files."), ctx())
        self.assertEqual(briefing.why_text(r).count("no verdict"), 1)

    def test_a_pipe_in_a_title_stays_in_its_cell(self) -> None:
        prs = [reviewed(number=1, title="a | b"), pr(number=2, author=BOB, title="c | d")]
        text = run_status(prs, fmt="brief")
        self.assertIn("a \\| b", row(text, 1))
        self.assertIn("| #2 | c \\| d | not in queue |", text)

    def test_no_question_about_a_pr_that_is_skipped_anyway(self) -> None:
        text = run_status([{**BLUE_WITH_LATE_COMMIT, "mergeable": "CONFLICTING"}], fmt="brief")
        self.assertNotIn("Need your answer", text)
        self.assertNotIn("Answer the Copilot questions", text)

    def test_confirm_plan_skips_update_when_up_to_date(self) -> None:
        r = gates.evaluate_pr(BLUE_WITH_LATE_COMMIT, ctx(behind={655: 0}))
        self.assertEqual(r["next"], "confirm")
        self.assertEqual(briefing.plan_text(r, "main", later=False), "ASK YOU first (Copilot), then merge")
        self.assertIn("update with main", briefing.plan_text(r, "main", later=True))
        r = gates.evaluate_pr(BLUE_WITH_LATE_COMMIT, ctx(behind={655: 2}))
        self.assertIn("update with main", briefing.plan_text(r, "main", later=False))

    def test_required_check_named_in_why(self) -> None:
        payload = [{"type": "required_status_checks", "parameters": {"required_status_checks": [{"context": "ci"}]}}]
        text = run_status([reviewed()], fmt="brief", rules=payload)
        self.assertIn("1 check(s) green (required: ci)", text)
