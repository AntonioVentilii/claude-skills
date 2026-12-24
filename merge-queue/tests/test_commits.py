"""Where a commit sits, and merges redone in a real repository."""

import subprocess
import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

from context import commits, github
from support import Json


class Repo:
    """A real repository, main and feature, built in `folder`."""

    def __init__(self, folder: Path) -> None:
        self.folder = folder
        self.git("init", "-q")
        self.commit("base", a="one", b="x")
        self.git("checkout", "-qb", "feature")
        self.commit("feature work", b="feature")

    def git(self, *args: str, check: bool = True) -> str:
        me = ["-c", "user.name=t", "-c", "user.email=t@t", "-c", "init.defaultBranch=main"]
        done = subprocess.run(["git", *me, *args], cwd=self.folder, capture_output=True, text=True, check=check)
        return done.stdout.strip()

    def commit(self, message: str, **files: str) -> str:
        for name, text in files.items():
            (self.folder / f"{name}.txt").write_text(text + "\n", encoding="utf-8")
        self.git("add", ".")
        self.git("commit", "-qm", message)
        return self.git("rev-parse", "HEAD")

    def main_moves(self, **files: str) -> None:
        self.git("checkout", "-q", "main")
        self.commit("main moves", **files)
        self.git("checkout", "-q", "feature")

    def parents(self, sha: str) -> list[str]:
        return self.git("rev-list", "--parents", "-n1", sha).split()[1:]

    def three_merges(self) -> dict[str, str]:
        """Merges of main into feature, by how they were made."""
        self.main_moves(a="two")
        self.git("merge", "-q", "--no-edit", "main")
        clean = self.git("rev-parse", "HEAD")
        self.main_moves(b="main")
        self.git("merge", "main", check=False)  # conflicts
        resolved = self.commit("Merge origin/main into feature", b="resolved by hand")
        self.main_moves(a="three")
        self.git("merge", "-q", "--no-commit", "main")
        edited = self.commit("Merge branch 'main' into feature", c="sneaked in")
        return {"clean": clean, "resolved": resolved, "edited": edited}


class BaseHistory(unittest.TestCase):
    def test_base_membership_uses_one_compare(self) -> None:
        calls: list[str] = []

        def fake_rest(path: str) -> tuple[bool, Json]:
            calls.append(path)
            if path.endswith("/compare/abc1234...main"):
                return True, {"commits": [{"sha": "m1"}, {"sha": "m2"}]}
            return True, {"status": "behind"}  # in_history: not in main

        with mock.patch.object(github, "rest", side_effect=fake_rest):
            in_base = commits.base_membership("o/r", "main", "abc1234")
            self.assertTrue(in_base("m1") and in_base("m2"))
            self.assertFalse(in_base("own"))
            self.assertFalse(in_base("own"))  # cached
        self.assertEqual(len(calls), 2)

    def test_behind_by_is_none_when_the_compare_fails(self) -> None:
        with mock.patch.object(github, "rest", return_value=(True, {"behind_by": 3})):
            self.assertEqual(commits.behind_by("o/r", "main", "abc"), 3)
        with mock.patch.object(github, "rest", return_value=(False, "HTTP 502")):
            self.assertIsNone(commits.behind_by("o/r", "main", "abc"))


class Checker(unittest.TestCase):
    def checker(self, url: str, code: int = 0) -> Any:
        remote = subprocess.CompletedProcess(["git"], code, url + "\n", "")
        with mock.patch.object(subprocess, "run", return_value=remote):
            return commits.make_merge_checker("Owner/Repo")

    def test_only_inside_a_clone_of_the_repository(self) -> None:
        for url in ("git@github.com:owner/repo.git", "https://github.com/Owner/Repo"):
            self.assertIsNotNone(self.checker(url), url)
        for url in (
            "https://github.com/owner/other",
            "https://github.com/notowner/repo",
            "git@github.com:notowner/repo",
        ):
            self.assertIsNone(self.checker(url), url)
        self.assertIsNone(self.checker("", code=2))

    def test_each_merge_is_redone_once(self) -> None:
        check = self.checker("https://github.com/owner/repo")
        with mock.patch.object(commits, "merge_check", return_value="clean") as redo:
            self.assertEqual([check("m", ["a", "b"]), check("m", ["a", "b"])], ["clean", "clean"])
        redo.assert_called_once()


class MergeCheck(unittest.TestCase):
    def test_merge_check_on_a_real_repo(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            repo = Repo(Path(folder))
            for kind, sha in repo.three_merges().items():
                self.assertEqual(commits.merge_check(sha, repo.parents(sha), cwd=folder), kind, kind)
            self.assertIsNone(commits.merge_check("0" * 40, ["1" * 40, "2" * 40], cwd=folder))  # unknown objects
