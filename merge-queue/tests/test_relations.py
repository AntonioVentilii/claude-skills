"""Pull requests stacked on each other, or touching the same files."""

import unittest

from context import copilot, gates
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
        self.assertNotIn("usually", w)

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

    def test_truncated_files_and_commits_fail_closed(self) -> None:
        many = {"totalCount": 150, "nodes": [{"path": "a"}]}
        out = status_json([reviewed(files=many)])
        self.assertIn("shared-files check only saw the first 100", " ".join(out["queue"][0]["warnings"]))
        big = {
            "totalCount": 150,
            "nodes": [
                {
                    "commit": {
                        "oid": "c1",
                        "parents": {"totalCount": 1},
                        "associatedPullRequests": {"totalCount": 0, "nodes": []},
                    }
                }
            ],
        }
        self.assertTrue(gates.rebase_risk(pr(prCommits=big))["unknown"])
        self.assertEqual(copilot.commits_after_review(pr(prCommits=big), "c1"), {"truncated": True})
        lots = {
            "totalCount": 1,
            "nodes": [
                {
                    "commit": {
                        "oid": "c1",
                        "parents": {"totalCount": 1},
                        "associatedPullRequests": {"totalCount": 9, "nodes": []},
                    }
                }
            ],
        }
        self.assertTrue(gates.rebase_risk(pr(prCommits=lots))["unknown"])
