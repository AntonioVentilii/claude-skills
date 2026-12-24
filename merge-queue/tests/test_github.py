"""How the script calls `gh`: the real command line, with only the process replaced."""

import subprocess
import unittest
from unittest import mock

from context import github


def answering(stdout: str = "", stderr: str = "", code: int = 0) -> "mock._patch[mock.MagicMock]":
    done = subprocess.CompletedProcess(["gh"], code, stdout, stderr)
    return mock.patch.object(subprocess, "run", return_value=done)


class GraphQL(unittest.TestCase):
    def test_variables_keep_their_type(self) -> None:
        with answering('{"data": {"ok": 1}}') as run:
            self.assertEqual(github.graphql("query Q", "o/r", cursor=None, draft=True, number=7, title="12"), {"ok": 1})
        # "12" looks like a number and stays a string: -f, not -F.
        typed = ["-F", "cursor=null", "-F", "draft=true", "-F", "number=7", "-f", "title=12"]
        self.assertEqual(
            run.call_args.args[0],
            ["gh", "api", "graphql", "-f", "query=query Q", "-f", "owner=o", "-f", "name=r", *typed],
        )

    def test_errors_in_the_answer_are_raised(self) -> None:
        with (
            answering('{"data": null, "errors": [{"message": "no such repo"}]}'),
            self.assertRaisesRegex(github.GhError, "no such repo"),
        ):
            github.graphql("query Q", "o/r")

    def test_an_answer_that_is_not_json_is_raised(self) -> None:
        with answering("<html>"), self.assertRaisesRegex(github.GhError, "not JSON: <html>"):
            github.graphql("query Q", "o/r")

    def test_a_failed_call_is_raised_with_its_message(self) -> None:
        with answering(stderr="HTTP 401", code=1), self.assertRaisesRegex(github.GhError, "HTTP 401"):
            github.graphql("query Q", "o/r")


class Rest(unittest.TestCase):
    def test_reads_json(self) -> None:
        with answering('[{"type": "deletion"}]') as run:
            self.assertEqual(github.rest("repos/o/r/rules"), (True, [{"type": "deletion"}]))
        self.assertEqual(run.call_args.args[0][-1], "repos/o/r/rules")

    def test_what_a_failure_says(self) -> None:
        for said, off_plan, nothing in (
            ("gh: Upgrade to GitHub Pro (HTTP 403)", True, True),
            ("gh: Not Found (HTTP 404)", False, True),
            ("gh: Resource not accessible by personal access token (HTTP 403)", False, True),
            ("gh: API rate limit exceeded (HTTP 403)", False, False),
            ("gh: Bad Gateway (HTTP 502)", False, False),
            ("<html>", False, False),
            ("", False, False),
        ):
            self.assertEqual((github.off_plan(said), github.nothing_to_see(said)), (off_plan, nothing), said)

    def test_a_failure_is_a_value_not_an_exception(self) -> None:
        with answering(stderr="HTTP 404", code=1):
            self.assertEqual(github.rest("x"), (False, "HTTP 404"))
        with answering("<html>"):
            self.assertEqual(github.rest("x"), (False, "<html>"))
