"""Whether what was pushed after the briefing is something the user approved."""

import unittest
from typing import Any

from context import heads
from support import MAIN_MERGED_IN, Json, merge_commit, plain_commit


def classify(*new: Json, **how: Any) -> Json:
    """What these commits, pushed on top of the approved head, amount to."""
    change: Json = heads.classify_head_change({"status": "ahead", "commits": list(new)}, "main", **how)
    return change


class NewCommits(unittest.TestCase):
    def test_a_commit_without_a_message_is_named_by_its_sha(self) -> None:
        compare = {"status": "ahead", "commits": [{"sha": "abcdef1234", "commit": {"message": ""}, "parents": []}]}
        self.assertEqual(
            heads.classify_head_change(compare, "main"),
            {"kind": "new_commits", "commits": ["abcdef1"]},
        )

    def test_classify_head_change(self) -> None:
        self.assertEqual(classify(merge_commit()), {"kind": "merges_only", "count": 1})
        self.assertEqual(classify(merge_commit("origin/main"))["kind"], "merges_only")
        ch = classify(merge_commit(), plain_commit())
        self.assertEqual(ch, {"kind": "new_commits", "commits": ["fix: tweak"]})
        self.assertEqual(heads.classify_head_change({"status": "diverged", "commits": []}, "main")["kind"], "rewritten")
        # a merge of some other branch is new work, not a base update
        self.assertEqual(classify(merge_commit("feat/x"))["kind"], "new_commits")

    def test_commits_github_does_not_list_are_not_vouched_for(self) -> None:
        compare = {"status": "ahead", "total_commits": 2, "commits": [merge_commit()]}
        ch = heads.classify_head_change(compare, "main")
        self.assertEqual(ch["kind"], "unverified")
        self.assertIn("1 of its 2", ch["error"])
        self.assertEqual(heads.classify_head_change({**compare, "total_commits": 1}, "main")["kind"], "merges_only")

    def test_merge_of_base_recognised_by_parents(self) -> None:
        odd = {
            "sha": "6443ff7",
            "parents": [{"sha": "feat"}, {"sha": "mainsha"}],
            "commit": {"message": "Merge origin/main into av/family-loans"},
        }
        # message alone doesn't match the standard git wording...
        self.assertEqual(classify(odd)["kind"], "new_commits")
        # ...but its second parent is in main's history: it is a merge of the base
        self.assertEqual(classify(odd, in_base=lambda s: s == "mainsha"), {"kind": "merges_only", "count": 1})
        # a merge of another branch stays new work, whatever its message says
        fake = {
            "sha": "x",
            "parents": [{"sha": "feat"}, {"sha": "other"}],
            "commit": {"message": "Merge branch 'main' into feat"},
        }
        self.assertEqual(classify(fake, in_base=lambda _: False)["kind"], "new_commits")

    def test_base_commits_brought_in_by_a_merge_are_not_new_work(self) -> None:
        in_base = {"m652", "m0"}.__contains__
        self.assertEqual(classify(*MAIN_MERGED_IN["commits"], in_base=in_base), {"kind": "merges_only", "count": 1})
        # a real new commit on top is still caught
        own = {"sha": "own", "parents": [{"sha": "5ef59a4"}], "commit": {"message": "feat: more"}}
        self.assertEqual(
            classify(*MAIN_MERGED_IN["commits"], own, in_base=in_base),
            {"kind": "new_commits", "commits": ["feat: more"]},
        )

    def test_hand_resolved_merge_mid_run_is_new_code(self) -> None:
        merge = {
            "sha": "r1",
            "parents": [{"sha": "f"}, {"sha": "m"}],
            "commit": {"message": "Merge origin/main into feature"},
        }
        in_base = {"m"}.__contains__
        self.assertEqual(classify(merge, in_base=in_base, merge_checker=lambda *_: "clean")["kind"], "merges_only")
        ch = classify(merge, in_base=in_base, merge_checker=lambda *_: "resolved")
        self.assertEqual(ch["kind"], "new_commits")
        self.assertIn("conflicts resolved by hand", ch["commits"][0])
        ch = classify(merge, in_base=in_base, merge_checker=lambda *_: None)
        self.assertEqual(ch, {"kind": "merges_only", "count": 1, "unchecked_merges": 1})


class Changes(unittest.TestCase):
    def test_diff_heads(self) -> None:
        before = {598: "aaaaaaa", 599: "1111111", 600: "2222222"}
        now = [
            {"number": 599, "title": "x", "headRefOid": "f3e972c999"},
            {"number": 600, "title": "y", "headRefOid": "2222222abc"},
            {
                "number": 610,
                "title": "chore(release): v1.57.0",
                "headRefOid": "r",
                "author": {"login": "av-automation"},
                "baseRefName": "main",
            },
        ]
        d = heads.diff_heads(before, now)
        self.assertEqual(d["changed"], [{"number": 599, "title": "x", "was": "1111111", "now": "f3e972c"}])
        self.assertEqual([a["number"] for a in d["appeared"]], [610])
        self.assertEqual(d["closed_or_merged"], [598])
