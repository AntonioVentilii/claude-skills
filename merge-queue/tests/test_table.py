"""The plain table, line by line: whoever reads it relies on its order and spacing."""

import unittest
from typing import Any

from context import table

READY = {
    "number": 12,
    "title": "feat: x",
    "author": "antonio",
    "next": "merge",
    "gates": {
        "copilot": {"status": "ok", "detail": "green, handled"},
        "approvals": {"detail": "approved by @bob"},
        "checks": {"state": "success", "failing": [], "pending": []},
        "up_to_date": {"behind_by": 0},
    },
    "blockers": [],
    "warnings": ["auto-merge already enabled (SQUASH)"],
}
DRAFT = {
    "number": 14,
    "title": "fix: y",
    "author": "bob",
    "next": "skip",
    "gates": {},
    "blockers": ["draft (not ready for review)", "hold label: wip"],
    "warnings": [],
}


def status(**changes: Any) -> dict[str, Any]:
    out = {
        "repo": "o/r",
        "base": "main",
        "viewer": "antonio",
        "permission": "ADMIN",
        "merge_method_note": "squash (preferred)",
        "copilot_mode": "auto",
        "repo_uses_copilot": True,
        "config": {"update": "merge", "author": "me"},
        "merge_mode": "direct",
        "notes": [],
        "queue": [],
        "excluded": [],
    }
    return {**out, **changes}


HEADER = [
    "# o/r -> main  (viewer @antonio, perm ADMIN, method squash (preferred))",
    "# copilot=auto uses=True  update=merge  author=me  merge=direct",
]


class Table(unittest.TestCase):
    def test_every_line_in_order(self) -> None:
        out = status(
            notes=["not run inside a clone"],
            queue=[READY, DRAFT],
            excluded=[{"number": 10, "title": "chore: release 1.0.0", "reason": "release PR"}],
        )
        self.assertEqual(
            list(table.table_lines(out)),
            [
                *HEADER,
                "# NOTE: not run inside a clone",
                "",
                "#12 [merge] feat: x (@antonio)",
                "    copilot: ok - green, handled",
                "    approvals: approved by @bob",
                "    checks: success failing=[] pending=[]",
                "    behind_by: 0",
                "    warn: auto-merge already enabled (SQUASH)",
                "#14 [skip] fix: y (@bob)",
                "    checks: None failing=None pending=None",
                "    BLOCKER: draft (not ready for review)",
                "    BLOCKER: hold label: wip",
                "\nExcluded:",
                "  #10 chore: release 1.0.0 - release PR",
            ],
        )

    def test_an_empty_queue_is_just_the_header(self) -> None:
        self.assertEqual(list(table.table_lines(status())), [*HEADER, ""])
