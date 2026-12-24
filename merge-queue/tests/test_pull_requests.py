"""Reading pull requests page by page, against a small fake of GitHub's GraphQL answers."""

import unittest
from typing import Any
from unittest import mock

from context import github, pull_requests

REPO = {"nameWithOwner": "o/r", "isPrivate": False}
PAGES = {None: ([1, 2], "c1"), "c1": ([3], "c2"), "c2": ([4], None)}


def fake_graphql(query: str, repo: str, **variables: Any) -> dict[str, Any]:
    if query == pull_requests.ONE_PR_QUERY:
        number = variables["number"]
        found = {"number": number} if number in (1, 2, 3, 4) else None
        return {"viewer": {"login": "me"}, "repository": {**REPO, "pullRequest": found}}
    numbers, following = PAGES[variables["cursor"]]
    page = {
        "pageInfo": {"hasNextPage": following is not None, "endCursor": following},
        "nodes": [{"number": n, "baseRefName": "main"} for n in numbers],
    }
    return {"viewer": {"login": "me"}, "repository": {**REPO, "pullRequests": page}}


class Reading(unittest.TestCase):
    def setUp(self) -> None:
        patcher = mock.patch.object(github, "graphql", side_effect=fake_graphql)
        self.graphql = patcher.start()
        self.addCleanup(patcher.stop)

    def cursors(self) -> list[str | None]:
        return [call.kwargs["cursor"] for call in self.graphql.call_args_list]

    def test_every_page_is_read_in_order(self) -> None:
        meta, prs, viewer = pull_requests.fetch_repo("o/r", None)
        self.assertEqual([p["number"] for p in prs], [1, 2, 3, 4])
        self.assertEqual((meta, viewer), (REPO, "me"))
        self.assertEqual(self.cursors(), [None, "c1", "c2"])

    def test_open_pr_bases_reads_every_page(self) -> None:
        self.assertEqual(pull_requests.open_pr_bases("o/r"), [(n, "main") for n in (1, 2, 3, 4)])
        self.assertEqual(self.cursors(), [None, "c1", "c2"])

    def test_listed_prs_keep_the_given_order_and_skip_missing_ones(self) -> None:
        meta, prs, _ = pull_requests.fetch_repo("o/r", [3, 99, 1])
        self.assertEqual([p["number"] for p in prs], [3, 1])
        self.assertEqual(meta, REPO)

    def test_a_missing_pr_is_an_error_when_asked_alone(self) -> None:
        with self.assertRaisesRegex(github.GhError, "#99 not found in o/r"):
            pull_requests.fetch_one("o/r", 99)


class Queries(unittest.TestCase):
    def test_braces_balance_and_both_queries_ask_for_the_same_fields(self) -> None:
        for query in (pull_requests.REPO_QUERY, pull_requests.ONE_PR_QUERY):
            self.assertEqual(query.count("{"), query.count("}"))
            self.assertIn(pull_requests.PR_FIELDS, query)
            self.assertIn(pull_requests.REPO_FIELDS, query)
