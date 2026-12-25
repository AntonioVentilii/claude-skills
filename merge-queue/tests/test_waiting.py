"""Waiting for CI or for a merge, on a clock the test moves."""

import json
import unittest
from typing import Any
from unittest import mock

from context import waiting
from support import Json, check_run, conn, head_checks, pr, run_main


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


class Waits(unittest.TestCase):
    """The commands on a clock that only `sleep` moves."""

    def run_on(self, answers: list[Json], *argv: str) -> tuple[int, Json, float]:
        """`answers` are read one per look, and the last one is read again."""
        clock = [1000.0]
        looks = iter(answers)
        last = answers[-1]

        def fetch(*_: Any) -> Json:
            return next(looks, last)

        def sleep(seconds: float) -> None:
            clock[0] += seconds

        with (
            mock.patch.object(waiting, "fetch_one", side_effect=fetch),
            mock.patch.object(waiting, "fetch_rules", return_value={"required_checks": []}),
            mock.patch.object(waiting.time, "time", side_effect=lambda: clock[0]),
            mock.patch.object(waiting.time, "sleep", side_effect=sleep),
        ):
            code, printed = run_main(argv[0], "--repo", "o/r", "--pr", "1", *argv[1:])
        return code, json.loads(printed), clock[0] - 1000

    def checks(self, conclusion: str | None) -> Json:
        return pr(commits=head_checks(conn(check_run(conclusion))))

    def test_each_command_has_its_own_patience(self) -> None:
        self.assertEqual(self.run_on([self.checks(None)], "wait-checks")[2], 540)
        self.assertEqual(self.run_on([pr()], "wait-merged")[2], 180)

    def test_a_failure_ends_the_wait_at_once(self) -> None:
        code, report, waited = self.run_on([self.checks("FAILURE")], "wait-checks")
        self.assertEqual((code, report["failing"], waited), (1, ["ci"], 0))

    def test_green_is_looked_at_twice(self) -> None:
        """A late workflow registers between the look that found it green and the answer."""
        green, late = self.checks("SUCCESS"), self.checks(None)
        code, _, waited = self.run_on([green, green, late, green], "wait-checks", "--settle-sec", "0")
        self.assertEqual((code, waited), (0, 20))

    def test_running_checks_are_pending_when_the_time_is_up(self) -> None:
        code, report, waited = self.run_on([self.checks(None)], "wait-checks", "--timeout-sec", "60")
        self.assertEqual((code, report["result"], waited), (2, "pending", 60))

    def test_no_ci_is_believed_after_the_settle_time(self) -> None:
        no_ci = pr(commits=conn({"commit": {"oid": "abc", "statusCheckRollup": None}}))
        code, report, waited = self.run_on([no_ci], "wait-checks", "--settle-sec", "90")
        self.assertEqual((code, report["result"]), (0, "none"))
        self.assertGreaterEqual(waited, 90)

    def test_the_old_head_does_not_count(self) -> None:
        old = {**self.checks("SUCCESS"), "headRefOid": "abcd1234"}
        code, report, _ = self.run_on([old], "wait-checks", "--not-sha", "ABCD123", "--timeout-sec", "60")
        self.assertEqual((code, report["reason"]), (2, "waiting for the updated head commit"))

    def test_a_merge_is_waited_for(self) -> None:
        code, report, waited = self.run_on([pr(), pr(), pr(merged=True)], "wait-merged", "--interval", "15")
        self.assertEqual((code, report, waited), (0, {"result": "merged"}, 30))

    def test_a_closed_pr_will_never_merge(self) -> None:
        self.assertEqual(self.run_on([pr(state="CLOSED")], "wait-merged")[:2], (3, {"result": "closed"}))

    def test_what_holds_a_merge_is_reported(self) -> None:
        code, report, _ = self.run_on([pr(mergeStateStatus="BEHIND")], "wait-merged")
        self.assertEqual((code, report["mergeStateStatus"]), (2, "BEHIND"))
