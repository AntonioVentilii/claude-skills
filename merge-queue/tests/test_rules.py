"""What GitHub enforces on the base branch, and the merge method it leaves."""

import unittest
from unittest import mock

from context import github, rules


class Method(unittest.TestCase):
    def test_fallback(self) -> None:
        meta = {"squashMergeAllowed": False, "rebaseMergeAllowed": True, "mergeCommitAllowed": True}
        self.assertEqual(rules.choose_method(meta, {}, "squash")[0], "rebase")
        self.assertEqual(rules.choose_method(meta, {"allowed_methods": {"merge"}}, "squash")[0], "merge")
        meta = {"squashMergeAllowed": True, "mergeCommitAllowed": True}
        self.assertEqual(rules.choose_method(meta, {"linear_history": True}, "merge")[0], "squash")


class Protection(unittest.TestCase):
    def test_no_rules_and_unreadable_rules_are_not_the_same(self) -> None:
        for said, hidden in (
            ("gh: Branch not protected (HTTP 404)", False),
            ("gh: Upgrade to GitHub Pro or make this repository public to enable this feature. (HTTP 403)", False),
            ("gh: Not Found (HTTP 404)", True),
            ("gh: Resource not accessible by personal access token (HTTP 403)", True),
        ):
            with mock.patch.object(github, "rest", side_effect=[(True, []), (False, said)]):
                found = rules.fetch_rules("o/r", "main")
            self.assertEqual((found["sources"], found["protection_hidden"]), ([], hidden), said)
        for said in ("gh: Bad Gateway (HTTP 502)", "gh: Forbidden (HTTP 403)", "gh: Not Found (HTTP 404)"):
            with (
                mock.patch.object(github, "rest", return_value=(False, said)),
                self.assertRaisesRegex(github.GhError, "can't read the rules"),
            ):
                rules.fetch_rules("o/r", "main")

    def test_a_plan_without_rules_has_none(self) -> None:
        said = "gh: Upgrade to GitHub Pro or make this repository public to enable this feature. (HTTP 403)"
        with mock.patch.object(github, "rest", return_value=(False, said)):
            found = rules.fetch_rules("o/r", "main")
        self.assertEqual((found["sources"], found["protection_hidden"]), ([], False))

    def test_a_native_merge_queue_is_noticed(self) -> None:
        with mock.patch.object(github, "rest", side_effect=[(True, [{"type": "merge_queue"}]), (True, {})]):
            self.assertTrue(rules.fetch_rules("o/r", "main")["merge_queue"])

    def test_classic_protection_adds_to_the_rulesets(self) -> None:
        rulesets = [{"type": "pull_request", "parameters": {"required_approving_review_count": 1}}]
        protection = {
            "required_status_checks": {"strict": True, "contexts": ["ci"]},
            "required_pull_request_reviews": {"required_approving_review_count": 2, "require_code_owner_reviews": True},
            "required_conversation_resolution": {"enabled": True},
            "required_linear_history": {"enabled": True},
        }
        answers = {
            "repos/o/r/rules/branches/main?per_page=100": (True, rulesets),
            "repos/o/r/branches/main/protection": (True, protection),
        }
        with mock.patch.object(github, "rest", side_effect=answers.__getitem__):
            found = rules.fetch_rules("o/r", "main")
        self.assertEqual(found["sources"], ["rulesets", "branch-protection"])
        self.assertEqual((found["required_approvals"], found["required_checks"]), (2, ["ci"]))
        for on in ("code_owner_review", "thread_resolution", "strict_up_to_date", "linear_history"):
            self.assertTrue(found[on], on)
