"""The CI state of a head commit."""

import unittest

from context import checks, gates
from support import check_run, conn, ctx, head_checks, pr, reviewed


class Summary(unittest.TestCase):
    def test_rerun_check_latest_wins(self) -> None:
        rerun = head_checks(conn(check_run("FAILURE"), check_run("SUCCESS")))
        self.assertEqual(checks.checks_summary(pr(commits=rerun))["state"], "success")

    def test_checks_of_another_commit_say_nothing_about_the_head(self) -> None:
        for commits in (head_checks(conn(check_run()), "SUCCESS", oid="old"), conn()):
            ck = checks.checks_summary(pr(commits=commits), ["ci"])
            self.assertEqual((ck["state"], ck["passed"]), ("pending", 0))

    def test_aggregate_state_wins_over_fetched_page(self) -> None:
        page = {"totalCount": 150, "nodes": [check_run()]}
        self.assertEqual(checks.checks_summary(pr(commits=head_checks(page, "FAILURE")))["state"], "failure")
        self.assertEqual(checks.checks_summary(pr(commits=head_checks(page, "PENDING")))["state"], "pending")

    def test_missing_required_check_is_pending(self) -> None:
        self.assertEqual(checks.checks_summary(pr(), ["ci", "e2e"])["state"], "pending")
        r = gates.evaluate_pr(reviewed(), ctx(rules={"required_approvals": 0, "required_checks": ["e2e"]}))
        self.assertEqual(r["next"], "wait_checks")
        self.assertEqual(checks.checks_summary(pr(), ["ci"])["state"], "success")
