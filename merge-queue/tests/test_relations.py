"""Pull requests stacked on each other, or touching the same files."""

import unittest

from context import relations
from support import Json, by_number, pr, reviewed, run_status, status_json


def touching(*paths: str) -> Json:
    return {"totalCount": len(paths), "nodes": [{"path": p} for p in paths]}


class Relations(unittest.TestCase):
    def test_stacked_dependents_flagged(self) -> None:
        queue = [
            reviewed(number=100, headRefName="av/base"),
            reviewed(number=101, baseRefName="av/base", headRefName="av/stacked"),
        ]
        out = status_json(queue)
        q = by_number(out)
        self.assertEqual(q[100]["dependents"], [101])
        self.assertIn("#101", " ".join(q[100]["warnings"]))
        self.assertIn("Stacked PRs", run_status(queue, fmt="brief"))

    def test_stacked_warning_survives_pr_filter(self) -> None:
        p = [reviewed(number=651, headRefName="av/finanza")]
        out = status_json(p, only=[651], open_prs=[*p, *(pr(number=n, baseRefName="av/finanza") for n in (652, 653))])
        self.assertEqual(out["queue"][0]["dependents"], [652, 653])
        w = " ".join(out["queue"][0]["warnings"])
        self.assertIn("can conflict", w)

    def test_shared_files_warned_in_briefing(self) -> None:
        p = [
            reviewed(number=659, files=touching("app/page.tsx", "docs/ai/reusability.md", "a.ts")),
            reviewed(number=665, files=touching("app/page.tsx", "docs/ai/reusability.md", "b.ts")),
            reviewed(number=666, files=touching("c.ts")),
        ]
        out = status_json(p)
        q = by_number(out)
        self.assertEqual(q[665]["overlaps"], {"659": ["app/page.tsx", "docs/ai/reusability.md"]})
        self.assertNotIn("overlaps", q[666])
        text = run_status(p, fmt="brief")
        self.assertIn("#665 and #659 both change `app/page.tsx`, `docs/ai/reusability.md`", text)

    def test_a_truncated_file_list_is_said(self) -> None:
        many = {"totalCount": 150, "nodes": [{"path": "a"}]}
        out = status_json([reviewed(files=many)])
        self.assertIn("shared-files check only saw the first 100", " ".join(out["queue"][0]["warnings"]))

    def test_the_first_of_two_prs_on_the_same_file_has_nothing_to_wait_for(self) -> None:
        prs = [pr(number=n, files=touching("a.py")) for n in (1, 2, 3)]
        queue: list[Json] = [
            {"number": n, "next": step, "warnings": []} for n, step in ((1, "merge"), (2, "skip"), (3, "update"))
        ]
        relations.note_overlaps(queue, prs)
        self.assertEqual([r.get("overlaps") for r in queue], [None, None, {1: ["a.py"]}])

    def test_nothing_is_stacked_on_the_branch_of_a_fork(self) -> None:
        fork = reviewed(number=1, headRefName="main", isCrossRepository=True)
        self.assertNotIn("dependents", by_number(status_json([fork, reviewed(number=2)]))[1])

    def test_a_pr_is_not_its_own_dependent(self) -> None:
        queue: list[Json] = [{"number": 1, "head": "main", "fork": False, "warnings": []}]
        relations.note_dependents(queue, [pr(number=1)], "main")
        self.assertNotIn("dependents", queue[0])
