"""Waiting for CI, on a clock the test moves."""

import json
import unittest
from typing import Any
from unittest import mock

from context import waiting
from support import Json, pr, run_main


class Settle(unittest.TestCase):
    def test_settle_window_restarts_on_a_new_head(self) -> None:
        """H1 is seen green; 100s later a push makes H2, also green on its
        first poll. The old code reused H1's timer (100s > 30s settle) and took
        H2 at once; H2 must first settle on its own."""
        now = {"t": 1000}  # not 0: a timer at t=0 is falsy and would hide the bug
        polls: list[tuple[int, str]] = []

        def fake_fetch(*_: Any) -> Json:
            h = "H1" if now["t"] < 1100 else "H2"
            polls.append((now["t"], h))
            return pr(headRefOid=h)

        def fake_sleep(_: float) -> None:
            now["t"] += 100 if now["t"] < 1100 else 10

        with (
            mock.patch.object(waiting, "fetch_one", side_effect=fake_fetch),
            mock.patch.object(waiting, "fetch_rules", return_value={"required_checks": []}),
            mock.patch.object(waiting.time, "time", side_effect=lambda: now["t"]),
            mock.patch.object(waiting.time, "sleep", side_effect=fake_sleep),
        ):
            code, printed = run_main("wait-checks", "--repo", "o/r", "--pr", "1", "--timeout-sec", "1000")
        self.assertEqual((code, json.loads(printed)["head"]), (0, "H2"))
        first_h2 = min(t for t, h in polls if h == "H2")
        accepted_at = polls[-1][0]
        self.assertGreaterEqual(accepted_at - first_h2, 30)  # H2 settled on its own timer
