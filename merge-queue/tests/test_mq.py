"""The commands, from the arguments to the exit code."""

import json
import unittest
from unittest import mock

from context import mq
from support import run_main


class Usage(unittest.TestCase):
    def test_a_bad_command_is_not_mistaken_for_pending(self) -> None:
        for bad in (["wait-checks"], ["wait-merged", "--pr", "x"], ["nope"], []):
            code, printed = run_main(*bad)
            self.assertEqual(code, 3, bad)
            self.assertIn("mq.py", json.loads(printed)["error"])


class Changes(unittest.TestCase):
    def test_changes_command(self) -> None:
        opened = [{"number": 599, "headRefOid": "f3e972c"}]
        with mock.patch.object(mq, "open_prs", return_value=opened):
            code, printed = run_main("changes", "--repo", "o/r", "--heads", "598=aaaaaaa 599=1111111")
        self.assertEqual(code, 0)
        out = json.loads(printed)
        self.assertEqual(out["closed_or_merged"], [598])
        self.assertEqual(out["changed"][0]["number"], 599)
        self.assertEqual(run_main("changes", "--repo", "o/r", "--heads")[0], 3)
