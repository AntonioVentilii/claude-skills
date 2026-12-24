"""The settings of a run: DEFAULTS, then config/repos.json, then the flags."""

from __future__ import annotations

import argparse
import json
import os
import re
from typing import Any

from arguments import NAME, UsageError

SKILL_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG_PATH = os.path.join(SKILL_DIR, "config", "repos.json")

# The settings that take one of a few values.
CHOICES = {
    "copilot": ("auto", "required", "off"),
    "update": ("merge", "rebase", "none"),
    "method": ("squash", "merge", "rebase"),
    "rebase_fallback": ("merge", "skip"),
}
# The names an entry of the config file may have, besides the notes.
ENTRY = rf"\*|{NAME}/(\*|{NAME})"
# The settings whose texts are regular expressions.
PATTERNS = ("exclude_title_patterns", "titles")
DEFAULTS: dict[str, Any] = {
    "author": "me",  # "me" | "all" | ["login", ...]
    "copilot": "auto",
    # How a PR behind the base is brought up to date, like GitHub's "Update
    # branch" button: "merge" = "Update with merge commit", the button's
    # default (gh pr update-branch N); "rebase" = "Update with rebase", opt-in
    # (--rebase); "none" = don't update. GitHub has no repo setting for the
    # button's method (the UI only remembers each user's last pick), so the
    # default follows GitHub's default.
    "update": "merge",
    "method": "squash",
    "exclude_labels": [
        "do-not-merge",
        "do not merge",
        "dont-merge",
        "wip",
        "work in progress",
        "hold",
        "on hold",
        "on-hold",
        "blocked",
        "no-merge-queue",
    ],
    "exclude_title_patterns": [r"^\s*\[?\s*(wip|draft|do not merge|dnm)\s*\]?\b"],
    "release": {
        "branches": [
            "release-please--*",
            "changeset-release/*",
            "release/*",
            "releases/*",
            "release-*",
            "prepare-release*",
            "chore/release*",
            "chore-release*",
        ],
        "labels": ["autorelease: pending", "autorelease: tagged", "release", "type: release"],
        "titles": [
            r"^(chore|build|ci|release)(\([^)]*\))?!?:\s*(prepare\s+)?release\b",
            r"^\s*\[?release\]?[\s:]",
            r"^\s*(release|bump version)\s+v?\d+\.\d+",
            r"^\s*v?\d+\.\d+\.\d+(\S*)\s*$",
            r"^chore(\([^)]*\))?:\s*version packages\b",
        ],
    },
    # Bot logins (prefix match, case-insensitive) whose comments count as a
    # human-equivalent answer to a Copilot review (e.g. an agent posting for you).
    "addressing_bots": ["claude"],
    "wait_timeout_minutes": 45,
    # Merge directly once everything is green (default). true = use GitHub
    # auto-merge (`gh pr merge --auto`) where the repo allows it. Opt-in only:
    # many users forbid --auto in their own instructions.
    "auto_merge": False,
    # When a rebase can't work (the PR carries commits already squash-merged
    # into the base, e.g. a PR that was stacked on one merged before it):
    # "merge" = update by merging the base in instead (only when the final
    # merge is a squash, so no merge commit reaches the base), "skip" = skip it.
    "rebase_fallback": "merge",
}


def deep_merge(a: dict[str, Any], b: dict[str, Any]) -> dict[str, Any]:
    out = dict(a)
    for k, v in b.items():
        out[k] = deep_merge(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else v
    return out


def _is_list_of_texts(value: Any) -> bool:
    return isinstance(value, list) and all(isinstance(x, str) and x for x in value)


def _bad_pattern(patterns: list[str]) -> str | None:
    for pattern in patterns:
        try:
            re.compile(pattern)
        except re.error as e:
            return f"{pattern!r} is not a regular expression ({e})"
    return None


def _problem(key: str, value: Any, default: Any) -> str | None:
    """What is wrong with a value of the config file, if anything."""
    if key == "author":
        fine = value in ("me", "all") or (_is_list_of_texts(value) and value)
        return None if fine else 'expected "me", "all" or a list of logins'
    if key in CHOICES:
        return None if value in CHOICES[key] else f"expected one of {', '.join(CHOICES[key])}"
    if isinstance(default, bool):
        return None if isinstance(value, bool) else "expected true or false"
    if isinstance(default, int):
        return None if type(value) is int and value > 0 else "expected a number above zero"
    if not _is_list_of_texts(value):
        return "expected a list of texts"
    return _bad_pattern(value) if key in PATTERNS else None


def _check(where: str, entry: Any, known: dict[str, Any]) -> None:
    """A key or value nobody understands would leave a gate on its default, or
    off, without a word: refuse it. Keys starting with "_" are notes."""
    if not isinstance(entry, dict):
        raise UsageError(f"{where}: expected an object with settings")
    for key, value in entry.items():
        if key.startswith("_"):
            continue
        if key not in known:
            raise UsageError(f"{where}: unknown setting `{key}`; the known ones are {', '.join(known)}")
        if isinstance(known[key], dict):
            _check(f"{where}: {key}", value, known[key])
            continue
        problem = _problem(key, value, known[key])
        if problem:
            raise UsageError(f"{where}: `{key}` is {json.dumps(value)}, {problem}")


def _entries(path: str) -> dict[str, Any]:
    """The entries by name, in lower case: GitHub's names ignore it."""
    try:
        with open(path, encoding="utf-8") as f:
            config = json.load(f)
    except FileNotFoundError:
        return {}
    except ValueError as e:
        raise UsageError(f"{path}: not JSON ({e})") from e
    if not isinstance(config, dict) or not isinstance(config.get("repos", {}), dict):
        raise UsageError(f"{path}: expected an object, with the settings of each repository under `repos`")
    entries: dict[str, Any] = config.get("repos", {})
    stray = [key for key in config if key != "repos" and not key.startswith("_")]
    stray += [name for name in entries if not re.fullmatch(ENTRY, name) and not name.startswith("_")]
    if stray:
        raise UsageError(f'{path}: `{stray[0]}` is not `repos`, or in it "*", "owner/*" or "owner/repo"')
    lowered = {name.lower(): entry for name, entry in entries.items()}
    if len(lowered) < len(entries):
        raise UsageError(f"{path}: two entries for the same name, apart from the case")
    # Every entry, not just the ones this run uses: a typo shows before the day it matters.
    for name, entry in lowered.items():
        if not name.startswith("_"):
            _check(f"{path}: {name}", entry, DEFAULTS)
    return lowered


def load_config(repo: str, path: str = CONFIG_PATH) -> dict[str, Any]:
    """The settings of `repo`: the most specific entry of the config file wins."""
    entries = _entries(path)
    cfg = DEFAULTS
    for key in ("*", f"{repo.split('/')[0]}/*".lower(), repo.lower()):
        cfg = deep_merge(cfg, entries.get(key, {}))
    return {**cfg, "author": _author(cfg["author"], "author")}


def _author(wanted: str | list[str], where: str) -> str | list[str]:
    """`me`, `all` or a list of logins, however the flag or the config file writes them."""
    texts = wanted.split(",") if isinstance(wanted, str) else wanted
    names = [name for name in (x.strip().lstrip("@") for x in texts) if name]
    if not names:
        raise UsageError(f"{where}: expected me, all, or logins")
    if "all" in names:
        return "all"
    return "me" if names == ["me"] else names


def who_is_me(author: str | list[str], viewer: str) -> str | list[str]:
    """`me` next to other logins stands for the viewer's own."""
    return author if isinstance(author, str) else [viewer if name == "me" else name for name in author]


def apply_cli_overrides(cfg: dict[str, Any], a: argparse.Namespace) -> dict[str, Any]:
    cfg = dict(cfg)
    if a.author is not None:
        cfg["author"] = _author(a.author, "--author")
    for k in CHOICES:
        v = getattr(a, k, None)
        if v:
            cfg[k] = v
    return cfg
