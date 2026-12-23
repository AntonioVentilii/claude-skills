"""The `N=value` pairs of the command line."""

from __future__ import annotations

import re
from collections.abc import Iterable, Iterator


class UsageError(Exception):
    """An argument the script can't act on."""


def _pairs(items: Iterable[str] | None, value: str, error: str) -> Iterator[tuple[int, str]]:
    """Each argument may hold several pairs separated by spaces or commas: zsh
    doesn't split an unquoted $HEADS, so `--approved-heads $HEADS` arrives as
    ONE argument there. Anything malformed is an error, never silently
    ignored: a skipped check is worse than a failed command."""
    for token in re.split(r"[\s,]+", " ".join(items or [])):
        if not token:
            continue
        pair = re.fullmatch(rf"#*(\d+)=({value})", token)
        if not pair:
            raise UsageError(error.format(token=repr(token)))
        yield int(pair[1]), pair[2]


def parse_heads(items: Iterable[str] | None) -> dict[int, str]:
    """`N=SHA` pairs."""
    error = "--approved-heads: bad entry {token}, expected N=SHA (hex)"
    return {n: sha.lower() for n, sha in _pairs(items, "[0-9a-fA-F]{4,40}", error)}


def parse_confirmed(items: Iterable[str] | None) -> dict[int, str]:
    """`N=REVIEW_ID` pairs: the Copilot review the user confirmed for PR N
    (review_id from the status JSON), so a later review isn't confirmed by it."""
    error = (
        "--confirmed: bad entry {token}, expected N=REVIEW_ID (review_id from the status"
        " JSON), so a newer Copilot review isn't confirmed by mistake"
    )
    return dict(_pairs(items, r".+", error))
