"""The limits check, on files the tests write."""

import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import check_limits


class Measure(unittest.TestCase):
    def measure(self, name: str, text: str) -> dict[str, dict[str, int]]:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        (Path(folder.name) / name).write_text(text, encoding="utf-8")
        with mock.patch.object(check_limits, "ROOT", Path(folder.name)):
            return check_limits.measure([name])

    def test_a_file_at_its_limit_is_fine_and_one_line_more_is_not(self) -> None:
        for name, limit in (("a.py", 300), ("SKILL.md", 500)):
            self.assertEqual(self.measure(name, "x\n" * limit)["lines"], {}, name)
            self.assertEqual(self.measure(name, "x\n" * (limit + 1))["lines"], {name: limit + 1})

    def test_other_files_have_no_line_limit(self) -> None:
        self.assertEqual(self.measure("notes.md", "x\n" * 900)["lines"], {})

    def test_dashes_used_as_a_break_are_counted_and_ranges_are_not(self) -> None:
        text = "one \u2014 two\u2014three \u2013 four, pages 10\u201320, Mon\u2013Fri\n"
        self.assertEqual(self.measure("notes.md", text)["dashes"], {"notes.md": 3})


class TrackedFiles(unittest.TestCase):
    def test_accents_are_read_and_deleted_files_are_not(self) -> None:
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(check_limits, "ROOT", Path(folder)):
            for name in ("perché.md", "gone.md", "photo.png"):
                (Path(folder) / name).write_text("x\n", encoding="utf-8")
            for command in (["init", "-q"], ["add", "."]):
                subprocess.run(["git", *command], cwd=folder, check=True)
            (Path(folder) / "gone.md").unlink()
            self.assertEqual(check_limits.tracked_files(), ["perché.md"])


class Baseline(unittest.TestCase):
    def test_a_file_may_not_get_worse(self) -> None:
        self.assertEqual(check_limits.compare("lines", {"a.py": 310}, {"a.py": 310}), [])
        self.assertIn("lines 311, allowed 310", check_limits.compare("lines", {"a.py": 311}, {"a.py": 310})[0])
        self.assertIn("lines 301, allowed 0", check_limits.compare("lines", {"new.py": 301}, {})[0])

    def test_a_better_file_lowers_its_baseline(self) -> None:
        self.assertIn("to 305", check_limits.compare("lines", {"a.py": 305}, {"a.py": 310})[0])

    def test_the_baseline_may_not_grow(self) -> None:
        self.assertEqual(check_limits.growth("lines", {"a.py": 305}, {"a.py": 310}), [])
        self.assertEqual(len(check_limits.growth("lines", {"a.py": 311, "new.py": 301}, {"a.py": 310})), 2)
