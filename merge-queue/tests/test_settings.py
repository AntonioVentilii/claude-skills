"""The layers of the settings."""

import json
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
