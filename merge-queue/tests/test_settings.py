"""The layers of the settings."""

import argparse
import json
import re
import tempfile
import unittest
from pathlib import Path
from typing import Any

from context import arguments, settings


class Config(unittest.TestCase):
    def load(self, text: str) -> Any:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "repos.json"
            path.write_text(text, encoding="utf-8")
            return settings.load_config("o/r", str(path))

    def test_layering(self) -> None:
        repos = {"repos": {"*": {"method": "merge"}, "o/*": {"copilot": "off"}, "o/r": {"update": "none"}}}
        cfg = self.load(json.dumps(repos))
        self.assertEqual((cfg["method"], cfg["copilot"], cfg["update"], cfg["author"]), ("merge", "off", "none", "me"))

    def test_the_defaults_and_the_file_in_the_repository_are_valid(self) -> None:
        self.assertEqual(self.load(json.dumps({"repos": {"o/r": settings.DEFAULTS}})), settings.DEFAULTS)
        self.assertEqual(settings.load_config("o/r"), settings.DEFAULTS)

    def test_a_note_and_a_list_of_logins_are_fine(self) -> None:
        cfg = self.load('{"repos": {"o/r": {"_why": "legacy", "author": ["alice"], "release": {"labels": []}}}}')
        self.assertEqual((cfg["author"], cfg["release"]["labels"]), (["alice"], []))

    def test_a_part_of_release_leaves_the_rest_on_its_default(self) -> None:
        release = self.load('{"repos": {"o/r": {"release": {"labels": ["ship"]}}}}')["release"]
        self.assertEqual(release, {**settings.DEFAULTS["release"], "labels": ["ship"]})

    def test_a_setting_nobody_understands_is_refused(self) -> None:
        wrong: list[tuple[str, Any]] = [
            ("copilot", "on"),
            ("copilot", None),
            ("copliot", "required"),
            ("author", "alice"),
            ("author", []),
            ("auto_merge", "false"),
            ("rebase_fallback", "none"),
            ("wait_timeout_minutes", "45"),
            ("wait_timeout_minutes", True),
            ("wait_timeout_minutes", 0),
            ("exclude_labels", "wip"),
            ("exclude_title_patterns", ["(wip"]),
            ("release", {"title": ["x"]}),
            ("release", {"titles": ["["]}),
            ("release", ["x"]),
        ]
        for key, value in wrong:
            with self.assertRaisesRegex(arguments.UsageError, "o/r", msg=f"{key}: {value}"):
                self.load(json.dumps({"repos": {"o/r": {key: value}}}))

    def test_a_typo_in_the_entry_of_another_repository_is_refused_too(self) -> None:
        with self.assertRaisesRegex(arguments.UsageError, "other/repo.*copliot"):
            self.load('{"repos": {"other/repo": {"copliot": "required"}}}')
        self.load('{"repos": {"_other/repo": {"copliot": "required"}}}')

    def test_names_are_read_as_github_reads_them(self) -> None:
        cfg = self.load('{"repos": {"O/*": {"method": "merge"}, "O/R": {"author": ["@alice", "me"]}}}')
        self.assertEqual((cfg["method"], cfg["author"]), ("merge", ["alice", "me"]))
        self.assertEqual(self.load('{"repos": {"o/r": {"author": ["bob", "all"]}}}')["author"], "all")

    def test_a_broken_file_is_refused(self) -> None:
        misplaced = ('{"repo": {}}', '{"o/r": {"copilot": "off"}}', '{"repos": {"r": {}}}', '{"repos": {"o/r/x": {}}}')
        unclear = ('{"repos": {"O/R": {}, "o/r": {}}}', '{"repos": {"o/r": false}}', '{"repos": {"o/r": []}}')
        for text in ("{", "[]", '{"repos": ["o/r"]}', '{"repos": {"o/r": "off"}}', *misplaced, *unclear):
            with self.assertRaises(arguments.UsageError, msg=text):
                self.load(text)


class Author(unittest.TestCase):
    def read(self, flag: str) -> Any:
        flags = argparse.Namespace(author=flag)
        return settings.who_is_me(settings.apply_cli_overrides({}, flags)["author"], "antonio")

    def test_the_flag(self) -> None:
        self.assertEqual((self.read("me"), self.read("@bob, all")), ("me", "all"))
        self.assertEqual(self.read("me,@bob,"), ["antonio", "bob"])
        for empty in ("", " , "):
            with self.assertRaises(arguments.UsageError, msg=repr(empty)):
                self.read(empty)


class Help(unittest.TestCase):
    def test_the_help_page_lists_every_setting_and_its_default(self) -> None:
        page = (Path(settings.SKILL_DIR) / "references" / "help.md").read_text(encoding="utf-8")
        rows = dict(re.findall(r"^\| `(\w+)` \| ([^|]+) \|", page, re.M))
        self.assertEqual(rows.keys(), settings.DEFAULTS.keys())
        for key, default in settings.DEFAULTS.items():
            if isinstance(default, list):
                self.assertTrue(rows[key].startswith("list of "), key)
            elif isinstance(default, dict):
                self.assertEqual(re.findall(r"`(\w+)`", rows[key]), list(default), key)
            else:
                shown = default if isinstance(default, str) else json.dumps(default)
                self.assertTrue(rows[key].startswith(f"`{shown}`"), key)
        for key, values in settings.CHOICES.items():
            self.assertEqual(tuple(re.findall(r"`(\w+)`", rows[key])), values, key)
