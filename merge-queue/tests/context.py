"""The scripts under test, importable from the tests folder."""

import importlib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

github = importlib.import_module("github")
pull_requests = importlib.import_module("pull_requests")
table = importlib.import_module("table")
