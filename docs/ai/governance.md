# Governance

## Truth hierarchy

Highest wins:

1. The code and skill text on `main`.
2. CI: the workflow [`checks.yml`](../../.github/workflows/checks.yml) and the rules of the `main`
   ruleset.
3. `CODEOWNERS`: Antonio reviews everything.
4. These pages.
5. [`AGENTS.md`](../../AGENTS.md) and the code standard.
6. Tool layers: [`CLAUDE.md`](../../CLAUDE.md) and any other.

A contradiction is a bug in the lower source: stop and ask, or fix the lower one in its own change.

## Protected paths

Read freely; change only when the task asks for it.

| Path | Why |
| ---- | --- |
| `name:` in any `SKILL.md` frontmatter, and the skill's folder name | The name is the slash command and the symlink target: renaming it breaks every install. |
| `description:` in any `SKILL.md` frontmatter | It decides when Claude runs the skill. |
| [`merge-queue/config/repos.json`](../../merge-queue/config/repos.json) | What overrides the defaults, for every run of the skill in the repositories it names. |
| `DEFAULTS` in [`merge-queue/scripts/settings.py`](../../merge-queue/scripts/settings.py) | The built-in defaults, below the config file. |
| The hard rules of a skill (`### Hard rules` in [`merge-queue/SKILL.md`](../../merge-queue/SKILL.md), the guardrails of a project profile) | They are what keeps the skill safe on real repositories. |
| [`limits-baseline.json`](../../.github/scripts/limits-baseline.json) | It lists what broke a limit before the gate. An entry is lowered or removed, never raised or added. |
| [`pyproject.toml`](../../pyproject.toml) | The rules of ruff and mypy. No exception for one file: fix the file. |
| [`.github/workflows/checks.yml`](../../.github/workflows/checks.yml) | It reports `checks-pass`, the check `main` requires. |
| [`LICENSE`](../../LICENSE) | Antonio chose MIT; only he changes it. |

## What an agent may do without asking

- Fix a typo, a broken link or a dash (rule 14) in skill text, when the meaning stays the same.
- Refactor a script without changing what it prints or returns, with the tests that prove it.
- Add tests.
- Update these pages so they match the code.

## What an agent must ask about first

- Merging anything: Antonio merges every pull request by hand.
- Changing what a skill does for whoever uses it: a new or changed rule, gate, default, trigger
  phrase, output or step.
- Adding, renaming or removing a skill.
- Deleting a file, a function, a dependency or a configuration.
- A new dependency, in a script or in CI. Scripts stay on the standard library.
- Running `merge-queue` (the skill or `mq.py` against a live repository) to try a change: it acts on
  real pull requests.
- Permissions, tokens, secrets, the repository settings and the `main` ruleset.

## Security

The repository is public. A security problem (a secret, a way for a skill to act where it should
not, a gate that can be bypassed) is never described in a pull request, an issue or a comment: tell
Antonio privately. He decides how it lands.

Project profiles under `prototype-to-app-port/references/` describe other repositories. They hold
what may be public about them, and nothing confidential: no secrets, no private URLs, no private
design sources.

## Meta-update map

Update the page in the same pull request as the change that makes it stale.

| When the change | Update |
| --------------- | ------ |
| adds, renames or removes a skill | the root `README.md` (list and install lines), `structure.md`, the layout in `AGENTS.md` |
| adds or moves a file or folder inside a skill | `structure.md` |
| adds a helper, a template, a constant or a test builder | `reusability.md` |
| changes how skill text or a script is written, or removes an anti-pattern | `patterns.md` |
| changes what a skill does or how it is invoked | its `references/help.md`, and the root `README.md` line when the summary changes |
| adds tests or a test command | `testing.md`, the commands in `AGENTS.md` |
| changes CI, a local gate or the PR conventions | `pr-and-ci.md` |
| changes the steps of a recurring kind of change | the page under `workflows/` |
| adds a rule every agent must know before any change | `AGENTS.md` |
