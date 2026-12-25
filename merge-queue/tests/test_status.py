"""A whole `status` run, from the answers of GitHub to the JSON."""

import unittest
from unittest import mock

from context import github, status
from support import (
    GREEN,
    MAIN_MERGED_IN,
    Json,
    by_number,
    carried,
    conn,
    merge_commit,
    plain_commit,
    pr,
    review,
    reviewed,
    row,
    run_status,
    status_json,
)


class Settings(unittest.TestCase):
    def test_json_output_with_allowed_merge_methods(self) -> None:
        out = status_json([reviewed()])
        self.assertEqual(out["rules"]["allowed_methods"], ["rebase", "squash"])
        self.assertEqual(out["merge_method"], "squash")

    def test_direct_merge_is_default(self) -> None:
        out = status_json([reviewed()])
        self.assertEqual(out["merge_mode"], "direct")
        self.assertIn("direct merge", run_status([reviewed()], fmt="brief"))
        out = status_json([reviewed()], cfg={"auto_merge": True})
        self.assertEqual(out["merge_mode"], "auto")
        out = status_json([reviewed()], cfg={"auto_merge": True}, meta={"autoMergeAllowed": False})
        self.assertEqual(out["merge_mode"], "direct")

    def test_other_rules_and_copilot_ruleset(self) -> None:
        payload: list[Json] = [
            {
                "type": "pull_request",
                "parameters": {
                    "required_approving_review_count": 0,
                    "require_code_owner_review": True,
                    "require_extra_approval_for_unattributed_changes": True,
                    "dismiss_stale_reviews_on_push": False,
                },
            },
            {"type": "code_quality", "parameters": {}},
            {"type": "copilot_code_review", "parameters": {"review_on_push": True}},
        ]
        p = [reviewed(number=651)]
        out = status_json(p, rules=payload)
        self.assertEqual(
            out["rules"]["other"], ["code_quality", "pull_request.require_extra_approval_for_unattributed_changes"]
        )
        self.assertEqual(out["rules"]["copilot_review"], {"review_on_push": True, "review_drafts": False})
        text = run_status(p, fmt="brief", rules=payload)
        self.assertIn("Other branch rules", text)
        self.assertIn("re-reviews after every push", text)

    def test_branch_only_rules_are_not_listed(self) -> None:
        payload: list[Json] = [
            {"type": t, "parameters": {}} for t in ("creation", "deletion", "non_fast_forward", "code_quality")
        ]
        out = status_json([reviewed()], rules=payload)
        self.assertEqual(out["rules"]["other"], ["code_quality"])

    def test_no_merge_method_nothing_actionable(self) -> None:
        meta = {"squashMergeAllowed": False, "mergeCommitAllowed": False, "rebaseMergeAllowed": False}
        out = status_json([reviewed()], meta=meta)
        self.assertEqual(out["queue"][0]["next"], "skip")
        self.assertIn("no merge method", " ".join(out["notes"]))

    def test_note_when_not_in_a_clone(self) -> None:
        out = status_json([reviewed()])
        self.assertIn("not run inside a clone", " ".join(out["notes"]))
        out = status_json([reviewed()], merge_checker=lambda *_: "clean")
        self.assertNotIn("not run inside a clone", " ".join(out["notes"]))


class ApprovedHeads(unittest.TestCase):
    def test_head_changed_since_briefing(self) -> None:
        p = [reviewed(number=108, headRefOid="9eb2543ffff")]
        # only a merge of main by someone else: continue, but say so
        out = status_json(
            p,
            only=[108],
            approved_heads=["108=64ad16b"],
            compare={"status": "ahead", "commits": [merge_commit("origin/main")]},
        )
        r = out["queue"][0]
        self.assertEqual(r["head_changed"]["kind"], "merges_only")
        self.assertNotEqual(r["next"], "skip")
        self.assertIn("pushed to it during the run", " ".join(r["warnings"]))
        # new work nobody approved: skip
        out = status_json(
            p,
            only=[108],
            approved_heads=["108=64ad16b"],
            compare={"status": "ahead", "commits": [plain_commit("feat: more")]},
        )
        r = out["queue"][0]
        self.assertEqual(r["next"], "skip")
        self.assertIn("feat: more", " ".join(r["blockers"]))
        # unchanged head: nothing to say
        out = status_json(p, only=[108], approved_heads=["108=9eb2543"])
        self.assertNotIn("head_changed", out["queue"][0])

    def test_missing_heads_are_reported(self) -> None:
        p = [reviewed(number=651, headRefOid="0505fb8aa"), reviewed(number=655, headRefOid="8298b6daa")]
        out = status_json(p, only=[651, 655], approved_heads=["651=0505fb8"])
        self.assertIn("#655: their head was NOT checked", " ".join(out["notes"]))

    def test_compare_failure_is_unverified_not_force_push(self) -> None:
        p = [reviewed(number=651, headRefOid="1111111aa")]
        out = status_json(p, only=[651], approved_heads=["651=0505fb8"])  # compare -> 404
        r = out["queue"][0]
        self.assertEqual(r["head_changed"]["kind"], "unverified")
        self.assertEqual(r["next"], "skip")
        self.assertIn("can't verify", " ".join(r["blockers"]))
        self.assertNotIn("rewritten", " ".join(r["blockers"]))

    def test_end_to_end_merge_of_main_mid_run_goes_ahead(self) -> None:
        p = [reviewed(number=657, headRefOid="5ef59a4")]
        out = status_json(
            p, only=[657], approved_heads=["657=a0bcdef"], compare=MAIN_MERGED_IN, base_commits=("m652", "m0")
        )
        r = out["queue"][0]
        self.assertEqual(r["head_changed"]["kind"], "merges_only")
        self.assertNotEqual(r["next"], "skip")

    def test_missing_approved_head_skips_the_pr(self) -> None:
        p = [reviewed(number=651, headRefOid="0505fb8aa"), reviewed(number=655, headRefOid="8298b6daa")]
        out = status_json(p, only=[651, 655], approved_heads=["651=0505fb8"])
        q = by_number(out)
        self.assertEqual(q[655]["next"], "skip")
        self.assertIn("no approved head given", " ".join(q[655]["blockers"]))
        self.assertNotEqual(q[651]["next"], "skip")


class Mergeability(unittest.TestCase):
    def test_only_the_prs_of_the_queue_are_waited_for(self) -> None:
        prs = [reviewed(number=1, mergeable="UNKNOWN"), pr(number=2, mergeable="UNKNOWN", title="chore: release 1.0.0")]
        with (
            mock.patch.object(status.time, "sleep") as slept,
            mock.patch.object(status, "fetch_one", return_value=reviewed(number=1)) as again,
        ):
            out = status_json(prs)
        self.assertEqual((slept.call_count, again.call_args.args), (1, ("o/r", 1)))
        self.assertEqual(by_number(out)[1]["next"], "merge")


class Queue(unittest.TestCase):
    def test_oldest_first_unless_the_user_gave_the_order(self) -> None:
        prs = [reviewed(number=3), reviewed(number=1), reviewed(number=2)]
        self.assertEqual([r["number"] for r in status_json(prs)["queue"]], [1, 2, 3])
        self.assertEqual([r["number"] for r in status_json(prs, only=[3, 1, 2])["queue"]], [3, 1, 2])

    def test_a_repo_that_uses_copilot_misses_its_review(self) -> None:
        self.assertEqual(status_json([pr()])["queue"][0]["next"], "skip")

    def test_rerun_no_longer_repeats_the_failing_plan(self) -> None:
        p = [reviewed(number=101), reviewed(number=102, prCommits=carried(100))]
        out = status_json(p, cfg={"update": "rebase"})
        q = by_number(out)
        self.assertEqual(q[101]["update_method"], "rebase")
        self.assertEqual(q[102]["update_method"], "merge")
        text = run_status(p, fmt="brief", cfg={"update": "rebase"})
        row102 = row(text, 102)
        self.assertIn("update with main via a merge commit", row102)
        self.assertNotIn("rebase", row102.split("|")[3])

    def test_update_method_always_in_json(self) -> None:
        out = status_json([pr(number=652), reviewed(number=653)])
        self.assertTrue(all("update_method" in r for r in out["queue"]))

    def test_up_to_date_gate_always_in_json(self) -> None:
        out = status_json([pr(number=663), reviewed(number=1)])
        self.assertTrue(all("up_to_date" in r["gates"] for r in out["queue"]))

    def test_skipped_prs_still_report_behind(self) -> None:
        out = status_json([pr(number=663)])  # skipped: no Copilot review
        r = out["queue"][0]
        self.assertEqual(r["next"], "skip")
        self.assertEqual(r["gates"]["up_to_date"]["behind_by"], 0)

    def test_pr_merged_by_someone_else_is_reported_as_such(self) -> None:
        p = [
            pr(
                number=668,
                state="MERGED",
                merged=True,
                mergedAt="2026-11-20T20:37:14Z",
                mergedBy={"login": "antonio"},
                headRefOid="67717e4aa",
                reviews=conn(review(GREEN)),
            )
        ]
        out = status_json(p, only=[668], approved_heads=["668=67717e4"])
        self.assertEqual(out["queue"], [])
        ex = out["excluded"][0]
        self.assertIn("already merged by @antonio at 2026-11-20T20:37:14Z", ex["reason"])

    def test_all_heads_cover_queued_and_excluded(self) -> None:
        p = [
            reviewed(number=598, headRefOid="aaaaaaa1"),
            pr(number=610, headRefOid="bbbbbbb2", title="chore(release): v1.57.0"),
        ]
        out = status_json(p)
        self.assertEqual(out["all_heads"], {"598": "aaaaaaa1", "610": "bbbbbbb2"})

    def test_without_the_list_of_open_prs_the_ones_read_are_used(self) -> None:
        prs = [reviewed(number=1, headRefName="a"), reviewed(number=2, baseRefName="a")]
        out = status_json(prs, only=[1, 2], open_prs=github.GhError("HTTP 502"))
        self.assertEqual(by_number(out)[1]["dependents"], [2])
        self.assertIn("couldn't be read", " ".join(out["notes"]))
