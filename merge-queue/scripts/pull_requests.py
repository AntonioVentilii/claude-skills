"""Reading pull requests, and the repository they belong to."""

from __future__ import annotations

from typing import Any

import github

PR_FIELDS = """
number title url isDraft createdAt state merged mergedAt mergedBy { login }
author { login __typename }
baseRefName headRefName headRefOid
isCrossRepository maintainerCanModify
labels(first: 100) { totalCount nodes { name } }
files(first: 100) { totalCount nodes { path } }
timelineItems(itemTypes: [BASE_REF_CHANGED_EVENT], last: 1) {
  nodes { ... on BaseRefChangedEvent { createdAt previousRefName currentRefName } } }
mergeable mergeStateStatus reviewDecision
autoMergeRequest { mergeMethod enabledAt }
reviewRequests(first: 20) { nodes { requestedReviewer { __typename ... on Actor { login } ... on Team { slug } } } }
reviews(last: 100) { totalCount nodes { id url author { login __typename } state body submittedAt commit { oid } } }
comments(last: 100) { nodes { url author { login __typename } createdAt } }
reviewThreads(first: 100) { totalCount nodes { isResolved isOutdated
  comments(first: 30) { nodes { url author { login __typename } createdAt pullRequestReview { id } } } } }
prCommits: commits(first: 100) { totalCount nodes { commit { oid messageHeadline
  parents(first: 2) { totalCount nodes { oid } }
  associatedPullRequests(first: 5) { totalCount nodes { number merged } } } } }
commits(last: 1) { nodes { commit { oid statusCheckRollup { state contexts(first: 100) { totalCount nodes {
  __typename
  ... on CheckRun { name status conclusion detailsUrl }
  ... on StatusContext { context state targetUrl }
} } } } } }
"""

REPO_FIELDS = """
nameWithOwner isPrivate viewerPermission
defaultBranchRef { name }
autoMergeAllowed squashMergeAllowed mergeCommitAllowed rebaseMergeAllowed deleteBranchOnMerge
"""

REPO_QUERY = (
    """
query($owner: String!, $name: String!, $cursor: String) {
  viewer { login }
  repository(owner: $owner, name: $name) {"""
    + REPO_FIELDS
    + """
    pullRequests(states: OPEN, first: 20, after: $cursor, orderBy: {field: CREATED_AT, direction: ASC}) {
      pageInfo { hasNextPage endCursor }
      nodes {"""
    + PR_FIELDS
    + """}
    }
  }
}
"""
)

ONE_PR_QUERY = (
    """
query($owner: String!, $name: String!, $number: Int!) {
  viewer { login }
  repository(owner: $owner, name: $name) {"""
    + REPO_FIELDS
    + "pullRequest(number: $number) {"
    + PR_FIELDS
    + """}
  }
}
"""
)

OPEN_BASES_QUERY = """
query($owner: String!, $name: String!, $cursor: String) {
  repository(owner: $owner, name: $name) {
    pullRequests(states: OPEN, first: 100, after: $cursor) {
      pageInfo { hasNextPage endCursor }
      nodes { number title baseRefName headRefOid author { login } }
    }
  }
}
"""


def open_prs(repo: str) -> list[dict[str, Any]]:
    """Every open pull request, with only the fields that tell one from another."""
    owner, name = repo.split("/", 1)
    out: list[dict[str, Any]] = []
    cursor = None
    while True:
        page = github.graphql(OPEN_BASES_QUERY, owner=owner, name=name, cursor=cursor)["repository"]["pullRequests"]
        out += page["nodes"]
        if not page["pageInfo"]["hasNextPage"]:
            return out
        cursor = page["pageInfo"]["endCursor"]


def open_pr_bases(repo: str) -> list[tuple[int, str]]:
    return [(n["number"], n["baseRefName"]) for n in open_prs(repo)]


def fetch_repo(repo: str, numbers: list[int] | None) -> tuple[dict[str, Any], list[dict[str, Any]], str]:
    """The repository, its open pull requests (or just `numbers`) and who is asking."""
    return _fetch_listed(repo, numbers) if numbers else _fetch_all_open(repo)


def _fetch_listed(repo: str, numbers: list[int]) -> tuple[dict[str, Any], list[dict[str, Any]], str]:
    owner, name = repo.split("/", 1)
    answers = [github.graphql(ONE_PR_QUERY, owner=owner, name=name, number=n) for n in numbers]
    prs = [a["repository"]["pullRequest"] for a in answers if a["repository"].get("pullRequest")]
    meta = {k: v for k, v in answers[0]["repository"].items() if k != "pullRequest"}
    return meta, prs, answers[-1]["viewer"]["login"]


def _fetch_all_open(repo: str) -> tuple[dict[str, Any], list[dict[str, Any]], str]:
    owner, name = repo.split("/", 1)
    prs: list[dict[str, Any]] = []
    cursor = None
    while True:
        answer = github.graphql(REPO_QUERY, owner=owner, name=name, cursor=cursor)
        page = answer["repository"].pop("pullRequests")
        prs += page["nodes"]
        if not page["pageInfo"]["hasNextPage"]:
            return answer["repository"], prs, answer["viewer"]["login"]
        cursor = page["pageInfo"]["endCursor"]


def fetch_one(repo: str, number: int) -> dict[str, Any]:
    owner, name = repo.split("/", 1)
    answer = github.graphql(ONE_PR_QUERY, owner=owner, name=name, number=number)
    pr: dict[str, Any] | None = answer["repository"].get("pullRequest")
    if not pr:
        raise github.GhError(f"PR #{number} not found in {repo}")
    return pr
