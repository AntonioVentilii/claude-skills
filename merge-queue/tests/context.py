"""The scripts under test, importable from the tests folder."""

import importlib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

approvals = importlib.import_module("approvals")
arguments = importlib.import_module("arguments")
briefing = importlib.import_module("briefing")
checks = importlib.import_module("checks")
commits = importlib.import_module("commits")
connections = importlib.import_module("connections")
copilot = importlib.import_module("copilot")
gates = importlib.import_module("gates")
github = importlib.import_module("github")
heads = importlib.import_module("heads")
mq = importlib.import_module("mq")
pull_requests = importlib.import_module("pull_requests")
relations = importlib.import_module("relations")
rules = importlib.import_module("rules")
settings = importlib.import_module("settings")
status = importlib.import_module("status")
table = importlib.import_module("table")
waiting = importlib.import_module("waiting")
