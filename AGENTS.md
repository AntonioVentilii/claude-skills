# AGENTS.md

The entry point for every coding agent working in this repository (Claude Code, Cursor, Codex,
Copilot and the rest). It is short on purpose: the detail lives under [`docs/ai/`](./docs/ai/).

## What this repository is

A public collection of [Claude Code Agent Skills](https://docs.claude.com/en/docs/claude-code/skills).
Each top-level folder is one skill: a `SKILL.md` that Claude reads as instructions, plus the
references, templates, scripts and tests it loads on demand. The root [`README.md`](./README.md) lists
the skills and says how to install them.

Things that are not obvious from the files:

- **A skill is a prompt, and its text is its behaviour.** Rewording a rule in a `SKILL.md`, a
  reference or a help page changes what Claude does for whoever uses the skill. Treat a change to
  that text like a change to code, and ask before changing what a skill does
  ([`governance.md`](./docs/ai/governance.md)).
- **The `description` in the frontmatter is the trigger.** Claude picks a skill by its description,
  so its phrases (in English and in Italian) decide when the skill runs.
- **Every skill is self-contained.** Each folder is symlinked on its own into `~/.claude/skills/`, so
  every file a skill ships (references, assets, scripts, config) lives in its folder and is named by a
  path inside it. The repository the user works in is a different thing: a skill reads it freely
  (`prototype-to-app-port` reads the app and the prototype it ports)
  ([`structure.md`](./docs/ai/structure.md)).
- **The clone is the live copy.** The symlinks point at a working clone, so a file edited in that
  clone changes the live skill at once. Work on a branch in a worktree or another clone.
- **`merge-queue` acts on real pull requests.** Its scripts read GitHub through the `gh` CLI,
  and the skill updates and merges pull requests with the user's own credentials. Its unit tests use
  no network; never run the skill against a repository to try a change.
- **The repository is public**, and so is everything in a pull request, an issue or a comment.

## Commands

```bash
python3 -m unittest discover -s merge-queue/tests    # the merge-queue gate logic, no network
python3 merge-queue/scripts/mq.py --help             # the subcommands; add one before --help for its flags
pip install -r .github/requirements-checks.txt       # the tools of the quality gate, in a virtual environment
make check                                           # every check CI runs (needs Node for jscpd)
```

The skills' scripts use the Python standard library only and need no install step; only the quality
gate has tools to install ([`pr-and-ci.md`](./docs/ai/pr-and-ci.md)).

## Layout

| Path | What it holds |
| ---- | ------------- |
| [`merge-queue/`](./merge-queue/) | Merge queue for repositories without GitHub's: briefing, gates, update, CI wait, merge |
| [`merge-queue/scripts/mq.py`](./merge-queue/scripts/mq.py) | The command the skill runs, and the gate logic (stdlib only) |
| [`merge-queue/scripts/`](./merge-queue/scripts/) | The modules `mq.py` imports: GitHub, pull requests, commits, settings, arguments |
| [`merge-queue/tests/test_mq.py`](./merge-queue/tests/test_mq.py) | Unit tests of `mq.py` (`unittest`) |
| [`merge-queue/config/repos.json`](./merge-queue/config/repos.json) | Per-repository defaults of the skill |
| [`prototype-to-app-port/`](./prototype-to-app-port/) | Methodology to port a design prototype into an app, with per-project profiles |
| [`sapiens/`](./sapiens/) | Concise but complete answer style |
| [`.github/`](./.github/) | The CI workflow, its check scripts and their pinned tools, `CODEOWNERS` |
| [`Makefile`](./Makefile), [`pyproject.toml`](./pyproject.toml) | The local gates; the ruff and mypy settings |
| [`docs/ai/`](./docs/ai/) | These agent docs |

More in [`docs/ai/structure.md`](./docs/ai/structure.md).

## The standard

Every change follows the code standard: [`docs/ai/code-standard.md`](./docs/ai/code-standard.md).
Cite its rules by number and name ("rule 5, one value, one place"). This repository adds only:

- **Skill text is held to the standard too.** Rules 5 (one value, one place), 9 (no smells) and 14
  (writing) apply to `SKILL.md` files, references and help pages as they do to code.
- **Logic that can be decided goes in a script, with tests.** A rule a skill must apply the same way
  every time lives in its script and is unit-tested; the `SKILL.md` says to run it and explains the
  result, without restating its lists.
- **Scripts use the standard library only.** A skill is installed by a symlink, with no install step.
- **Every skill has a help page**, `references/help.md`, shown by a `## Help` section near the top of
  its `SKILL.md`.
- **The repository is public.** A security problem goes to Antonio privately, never into a pull
  request, issue or comment ([`governance.md`](./docs/ai/governance.md#security)).

## Before you change something, read

| You are about to | Read first |
| ---------------- | ---------- |
| change anything | [`docs/ai/governance.md`](./docs/ai/governance.md) |
| add a skill, a file or a folder | [`docs/ai/structure.md`](./docs/ai/structure.md) |
| write a helper, a template or a constant | [`docs/ai/reusability.md`](./docs/ai/reusability.md) |
| write skill text, a script function or an error | [`docs/ai/patterns.md`](./docs/ai/patterns.md) |
| add a new skill | [`docs/ai/workflows/add-a-skill.md`](./docs/ai/workflows/add-a-skill.md) |
| change what a skill says or does | [`docs/ai/workflows/change-a-skill.md`](./docs/ai/workflows/change-a-skill.md) |
| change a gate or a subcommand of `mq.py` | [`docs/ai/workflows/change-merge-queue-logic.md`](./docs/ai/workflows/change-merge-queue-logic.md) |
| test or verify a change | [`docs/ai/testing.md`](./docs/ai/testing.md) |
| open a pull request | [`docs/ai/pr-and-ci.md`](./docs/ai/pr-and-ci.md) |

## Truth hierarchy

Highest wins: the code on `main`, then CI, then `CODEOWNERS`, then `docs/ai/**`, then this
file, then tool layers ([`CLAUDE.md`](./CLAUDE.md) and the like). On a contradiction, stop and ask.

## Keep these docs true

A pull request that adds a pattern, a shared helper, a convention or a workflow updates the matching
page in the same pull request; [`docs/ai/governance.md`](./docs/ai/governance.md#meta-update-map) says
which page covers which change. Docs that no longer match the code are a bug.
