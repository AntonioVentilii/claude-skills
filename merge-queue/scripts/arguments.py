"""The repository, the commit, the PR numbers and the `N=value` pairs of the command line."""

from __future__ import annotations

import argparse
import re
from collections.abc import Iterable, Iterator

SHA = r"[0-9a-fA-F]{4,40}"
# An owner or a repository.
NAME = r"[\w.-]+"


class UsageError(Exception):
    """An argument the script can't act on."""


def repo_name(text: str) -> str:
    """For argparse: `owner/repo`."""
    if not re.fullmatch(f"{NAME}/{NAME}", text):
        raise argparse.ArgumentTypeError(f"expected owner/repo, got {text!r}")
    return text


def commit_sha(text: str) -> str:
    """For argparse: a commit, as the start of its SHA or the whole of it."""
    if not re.fullmatch(SHA, text):
        raise argparse.ArgumentTypeError(f"expected the SHA of a commit, got {text!r}")
    return text.lower()


def _tokens(items: Iterable[str]) -> list[str]:
    """Each argument may hold several values separated by spaces or commas: zsh
    doesn't split an unquoted $HEADS, so `--approved-heads $HEADS` arrives as
    ONE argument there."""
    return [token for token in re.split(r"[\s,]+", " ".join(items)) if token]


def parse_numbers(items: Iterable[str] | None) -> list[int] | None:
    """The PRs of `--pr`, each once; None when the flag was left out. The flag
    without a number (an empty variable) must not read as "every open PR"."""
    if items is None:
        return None
    tokens = _tokens(items)
    bad = next((token for token in tokens if not re.fullmatch(r"#?\d+", token)), None)
    if bad or not tokens:
        raise UsageError(f"--pr: {f'bad entry {bad!r}, expected' if bad else 'pass'} the number of a PR")
    return list(dict.fromkeys(int(token.lstrip("#")) for token in tokens))


def _pairs(items: Iterable[str] | None, value: str, error: str) -> Iterator[tuple[int, str]]:
    """Anything malformed is an error, never silently ignored: a skipped check
    is worse than a failed command."""
    for token in _tokens(items or []):
        pair = re.fullmatch(rf"#*(\d+)=({value})", token)
        if not pair:
            raise UsageError(error.format(token=repr(token)))
        yield int(pair[1]), pair[2]


def parse_heads(items: Iterable[str] | None, flag: str = "--approved-heads") -> dict[int, str]:
    """`N=SHA` pairs."""
    error = flag + ": bad entry {token}, expected N=SHA (hex)"
    return {n: sha.lower() for n, sha in _pairs(items, SHA, error)}


def parse_confirmed(items: Iterable[str] | None) -> dict[int, str]:
    """`N=REVIEW_ID` pairs: the Copilot review the user confirmed for PR N
    (review_id from the status JSON), so a later review isn't confirmed by it."""
    error = (
        "--confirmed: bad entry {token}, expected N=REVIEW_ID (review_id from the status"
        " JSON), so a newer Copilot review isn't confirmed by mistake"
    )
    return dict(_pairs(items, r".+", error))
