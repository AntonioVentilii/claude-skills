"""The pairs of the command line."""

import unittest

from context import arguments
from support import run_main


class Pairs(unittest.TestCase):
    def test_heads_split_inside_one_argument(self) -> None:
        # zsh passes an unquoted $HEADS as ONE argument
        self.assertEqual(
            arguments.parse_heads(["651=0505fb8 655=8298B6D,658=59ee43f"]),
            {651: "0505fb8", 655: "8298b6d", 658: "59ee43f"},
        )
        self.assertEqual(arguments.parse_heads(["651=0505fb8", "655=8298b6d"]), {651: "0505fb8", 655: "8298b6d"})

    def test_bad_heads_are_an_error_not_a_skipped_check(self) -> None:
        for bad in (["651"], ["651=xyz!"], ["abc=0505fb8"], ["651=0505fb8 655"]):
            with self.assertRaises(arguments.UsageError, msg=bad):
                arguments.parse_heads(bad)
        code, printed = run_main("status", "--repo", "o/r", "--approved-heads", "651=nothex")
        self.assertEqual(code, 3)
        self.assertIn("bad entry", printed)

    def test_confirmed_needs_review_ids(self) -> None:
        self.assertEqual(arguments.parse_confirmed(["656=PRR_abc 14=PRR_def"]), {656: "PRR_abc", 14: "PRR_def"})
        with self.assertRaises(arguments.UsageError):
            arguments.parse_confirmed(["656"])
        self.assertEqual(run_main("status", "--repo", "o/r", "--confirmed", "656")[0], 3)
        code, printed = run_main("status", "--repo", "o/r", "--approved-heads")
        self.assertEqual(code, 3)
        self.assertIn("without values", printed)
