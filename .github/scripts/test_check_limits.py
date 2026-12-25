"""The limits check, on files the tests write."""

import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import check_limits


class Problems(unittest.TestCase):
    def problems(self, name: str, text: str) -> list[str]:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        (Path(folder.name) / name).write_text(text, encoding="utf-8")
        with mock.patch.object(check_limits, "ROOT", Path(folder.name)):
            return check_limits.problems([name])

    def test_a_file_at_its_limit_is_fine_and_one_line_more_is_not(self) -> None:
        for name, limit in (("a.py", 300), ("SKILL.md", 500)):
            self.assertEqual(self.problems(name, "x\n" * limit), [])
            self.assertEqual(self.problems(name, "x\n" * (limit + 1)), [f"{name}: {limit + 1} lines, allowed {limit}"])

    def test_other_files_have_no_line_limit(self) -> None:
        self.assertEqual(self.problems("notes.md", "x\n" * 900), [])

    def test_dashes_used_as_a_break_are_counted_and_ranges_are_not(self) -> None:
        text = "one \u2014 two\u2014three \u2013 four, pages 10\u201320, Mon\u2013Fri\n"
        self.assertEqual(self.problems("notes.md", text), ["notes.md: 3 dash(es) used as a break"])


class TrackedFiles(unittest.TestCase):
    def test_accents_are_read_and_deleted_files_are_not(self) -> None:
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(check_limits, "ROOT", Path(folder)):
            for name in ("perché.md", "gone.md", "photo.png"):
                (Path(folder) / name).write_text("x\n", encoding="utf-8")
            for command in (["init", "-q"], ["add", "."]):
                subprocess.run(["git", *command], cwd=folder, check=True)
            (Path(folder) / "gone.md").unlink()
            self.assertEqual(check_limits.tracked_files(), ["perché.md"])
