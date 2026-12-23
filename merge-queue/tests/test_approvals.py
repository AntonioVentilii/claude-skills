"""What reviewers said, against what the rules ask."""

import unittest

from context import approvals
from support import pr


class Explanation(unittest.TestCase):
    def test_code_owner_rule_explained_in_approvals(self) -> None:
        r = approvals.eval_approvals(pr(), {"code_owner_review": True})
        self.assertTrue(r["ok"])
        self.assertIn("code-owner rule exists but GitHub doesn't apply it here: no CODEOWNERS file", r["detail"])
