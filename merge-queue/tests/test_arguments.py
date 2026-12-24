"""The numbers and pairs of the command line."""

import unittest

from context import arguments
from support import run_main


class Numbers(unittest.TestCase):
    def test_split_inside_one_argument_and_read_once(self) -> None:
        self.assertEqual(arguments.parse_numbers(["12 #15,9", "12"]), [12, 15, 9])
        self.assertIsNone(arguments.parse_numbers(None))

    def test_no_number_is_an_error_not_every_open_pr(self) -> None:
        for bad in (["--pr"], ["--pr", ""], ["--pr", "12 x"], ["--pr", "12=0505fb8"]):
            self.assertEqual(run_main("status", "--repo", "o/r", *bad)[0], 3, bad)


class Values(unittest.TestCase):
    def test_a_repository_is_owner_and_name(self) -> None:
        for bad in ("foo", "", "o/r/x", "https://github.com/o/r"):
            for command in (["status"], ["wait-checks", "--pr", "1"]):
                code, printed = run_main(*command, "--repo", bad)
                self.assertEqual(code, 3, bad)
                self.assertIn("expected owner/repo", printed)

    def test_an_empty_old_head_is_not_left_unchecked(self) -> None:
        for bad in ("", "HEAD"):
            code, printed = run_main("wait-checks", "--repo", "o/r", "--pr", "1", "--not-sha", bad)
            self.assertEqual(code, 3, bad)
            self.assertIn("expected the SHA", printed)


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
        for empty in ([], [""], [" , "]):
            code, printed = run_main("status", "--repo", "o/r", "--approved-heads", *empty)
            self.assertEqual(code, 3, empty)
            self.assertIn("without values", printed)

    def test_the_error_names_the_flag_it_is_about(self) -> None:
        self.assertIn("--heads: bad entry", run_main("changes", "--repo", "o/r", "--heads", "1")[1])
