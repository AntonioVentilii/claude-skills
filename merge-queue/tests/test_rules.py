"""The merge method the repository leaves."""

import unittest

from context import rules


class Method(unittest.TestCase):
    def test_fallback(self) -> None:
        meta = {"squashMergeAllowed": False, "rebaseMergeAllowed": True, "mergeCommitAllowed": True}
        self.assertEqual(rules.choose_method(meta, {}, "squash")[0], "rebase")
        self.assertEqual(rules.choose_method(meta, {"allowed_methods": {"merge"}}, "squash")[0], "merge")
        meta = {"squashMergeAllowed": True, "mergeCommitAllowed": True}
        self.assertEqual(rules.choose_method(meta, {"linear_history": True}, "merge")[0], "squash")
