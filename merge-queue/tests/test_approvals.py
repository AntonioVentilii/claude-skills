"""What reviewers said, against what the rules ask."""

import unittest

from context import approvals
from support import BOB, CP, LATER, Json, conn, pr, review


class Explanation(unittest.TestCase):
    def test_code_owner_rule_explained_in_approvals(self) -> None:
        r = approvals.eval_approvals(pr(), {"code_owner_review": True})
        self.assertTrue(r["ok"])
        self.assertIn("code-owner rule exists but GitHub doesn't apply it here: no CODEOWNERS file", r["detail"])


class Opinions(unittest.TestCase):
    def judge(self, *reviews: Json, decision: str | None = None) -> Json:
        r: Json = approvals.eval_approvals(pr(reviews=conn(*reviews), reviewDecision=decision), {})
        return r

    def test_the_latest_opinion_of_a_person_counts(self) -> None:
        against = review("no", author=BOB, state="CHANGES_REQUESTED")
        for state in ("APPROVED", "DISMISSED"):
            later = review("", at=LATER, author=BOB, state=state)
            self.assertTrue(self.judge(later, against)["ok"], state)
        # a comment is not an opinion: it takes nothing back
        self.assertFalse(self.judge(against, review("hm", at=LATER, author=BOB))["ok"])

    def test_copilot_has_no_say_in_approvals(self) -> None:
        self.assertTrue(self.judge(review("", author=CP, state="CHANGES_REQUESTED"))["ok"])
        self.assertNotIn("approval(s) anyway", self.judge(review("", author=CP, state="APPROVED"))["detail"])

    def test_who_approved_is_named(self) -> None:
        r = self.judge(review("", author=BOB, state="APPROVED"), decision="APPROVED")
        self.assertEqual((r["ok"], r["detail"]), (True, "approved by @bob"))
