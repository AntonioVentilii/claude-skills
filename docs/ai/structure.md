# Structure

## The folders

```text
<skill>/                 one folder per skill, named like the skill
  SKILL.md               frontmatter (name, description) and the instructions Claude follows
  references/            pages the SKILL.md loads when it needs them
    help.md              the help page, shown on "help" (every skill has one)
  assets/                templates the user copies (prototype-to-app-port)
  scripts/               executable helpers the SKILL.md runs (merge-queue)
  tests/                 unit tests of the scripts (merge-queue)
  config/                per-repository settings read by the scripts (merge-queue)
.github/
  CODEOWNERS             who reviews what: Antonio, everything
  workflows/checks.yml   the quality gate, ending in the checks-pass job
  scripts/               the checks written for this repository, and the limits baseline
  requirements-checks.txt  the pinned tools of the gate
Makefile                 the commands of the gate, run by CI and locally
pyproject.toml           ruff and mypy settings, with their baselines
docs/ai/                 these agent docs
AGENTS.md, CLAUDE.md     the entry point for agents, and its pointer
README.md                the skills list and how to install them, for people
LICENSE                  MIT
```

Today's skills:

| Skill | Files beyond `SKILL.md` and `references/help.md` |
| ----- | ------------------------------------------------ |
| [`merge-queue/`](../../merge-queue/) | `scripts/` (`mq.py` and the modules it imports), `tests/`, `config/repos.json`, `references/mcp-fallback.md` |
| [`prototype-to-app-port/`](../../prototype-to-app-port/) | `references/` (orchestration, decisions and tracker, agent prompt, project profiles), `assets/` (tracker and kickoff templates) |
| [`sapiens/`](../../sapiens/) | none |

## Where new things go

- **A new skill**: a new top-level folder named like its `name:`, with `SKILL.md` and
  `references/help.md` ([`workflows/add-a-skill.md`](./workflows/add-a-skill.md)). Ask first.
- **Detail a skill needs only sometimes**: a page in its `references/`, loaded from the `SKILL.md`
  at the step that needs it, so the `SKILL.md` stays short.
- **A file the user copies and fills in**: the skill's `assets/`.
- **Logic that must give the same answer every time**: a function in the skill's `scripts/`, with a
  test in its `tests/`.
- **A new project for `prototype-to-app-port`**: `references/project-profile-<project>.md`, copied
  from `project-profile-TEMPLATE.md`.
- **A check of this repository itself**: a script in `.github/scripts/`, a target in the `Makefile`
  and an entry in the matrix of `checks.yml`.
- **Per-repository settings of `merge-queue`**: an entry in `config/repos.json`, never a new file.

## Which way dependencies point

- A skill's own files (references, assets, scripts, config) live inside its folder. It is installed by
  a symlink to that folder alone, so a path into another skill or into this repository's root does not
  exist on an installed machine. The user's working repository is not one of those files: a skill
  reads it as its task needs (`prototype-to-app-port` reads the target app and the prototype).
- Inside a skill, `SKILL.md` points to its references, assets and scripts by their path in the folder.
- Tests import the module they test. Scripts import only the standard library and the modules next to
  them; `mq.py` is the entry point, and no module imports it.
- Nothing in a skill reads `docs/ai/`, `AGENTS.md` or the root `README.md`.
