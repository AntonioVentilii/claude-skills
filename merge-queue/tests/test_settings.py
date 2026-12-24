"""The layers of the settings."""

import json
import re
import tempfile
import unittest
from pathlib import Path

from context import settings


class Config(unittest.TestCase):
    def test_layering(self) -> None:
        repos = {"repos": {"*": {"method": "merge"}, "o/*": {"copilot": "off"}, "o/r": {"update": "none"}}}
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        path = Path(folder.name) / "repos.json"
        path.write_text(json.dumps(repos), encoding="utf-8")
        cfg = settings.load_config("o/r", str(path))
        self.assertEqual((cfg["method"], cfg["copilot"], cfg["update"], cfg["author"]), ("merge", "off", "none", "me"))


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
