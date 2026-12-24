"""Whether what was pushed after the briefing is something the user approved."""

import unittest

from context import heads


class NewCommits(unittest.TestCase):
    def test_a_commit_without_a_message_is_named_by_its_sha(self) -> None:
        compare = {"status": "ahead", "commits": [{"sha": "abcdef1234", "commit": {"message": ""}, "parents": []}]}
        self.assertEqual(
            heads.classify_head_change(compare, "main"),
            {"kind": "new_commits", "commits": ["abcdef1"]},
        )
