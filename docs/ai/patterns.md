# Patterns

The patterns this repository uses, with an example of each. Follow them; the anti-patterns at the
end are named so nobody copies them.

## Skill text

- **Frontmatter: `name` and a `description` that says when to run.** The description names what the
  skill does, then the phrases that should trigger it, in English and in Italian, and the help
  phrases. Folded with `>-` or `>`. Example: [`merge-queue/SKILL.md:1`](../../merge-queue/SKILL.md).
- **A `## Help` section near the top.** On "help", "aiuto", "?" or "come si usa" it shows
  `references/help.md`, translated into the user's language, and stops without acting. Example:
  [`sapiens/SKILL.md:23`](../../sapiens/SKILL.md).
- **The help page shows, it does not explain.** What the skill does in a few lines, then a table of
  "You type / What happens" examples. Example:
  [`merge-queue/references/help.md`](../../merge-queue/references/help.md).
- **Progressive disclosure.** `SKILL.md` holds the steps; detail needed at one step lives in
  `references/` and is loaded there. Example: the list of references at
  [`prototype-to-app-port/SKILL.md:49`](../../prototype-to-app-port/SKILL.md).
- **One placeholder for the skill's own folder.** `merge-queue` writes `SKILL/...` for paths inside
  the skill, and says so where it first uses it ([`merge-queue/SKILL.md`](../../merge-queue/SKILL.md)).
- **Swappable profiles for per-project detail.** The method stays generic; what is specific to one
  project goes in a profile copied from a template
  ([`project-profile-TEMPLATE.md`](../../prototype-to-app-port/references/project-profile-TEMPLATE.md)).
- **Hard rules stated as rules.** What the skill must never do is a short list of its own
  ("Hard rules" in [`merge-queue/SKILL.md`](../../merge-queue/SKILL.md)).
- **The user's language.** Output the user reads (a briefing, a report, the help page) is translated
  into the language the user wrote in.

## Scripts

- **Standard library only**, Python 3 with `from __future__ import annotations`.
- **The docstring of the entry point is the manual**: subcommands and exit codes, reused as the
  `--help` text (`_parser` in [`mq.py`](../../merge-queue/scripts/mq.py)).
- **One concern, one module.** [`mq.py`](../../merge-queue/scripts/mq.py) reads the command line and prints;
  the work is in the modules next to it, listed in [`reusability.md`](./reusability.md).
- **I/O apart from logic.** `evaluate_pr` in [`gates.py`](../../merge-queue/scripts/gates.py) and
  everything it calls are functions of data already fetched, so a gate is tested without a network. The
  one thing done on demand is redoing a merge with git, through the `merge_checker` in `ctx`, which a
  test replaces.
- **One gate, one function that explains itself.** A gate returns what it found and a `detail` a
  person can read (`eval_copilot`, `eval_approvals`); only `gates.py` turns that into a blocker.
- **Every GitHub call goes through [`github.py`](../../merge-queue/scripts/github.py)**, written
  `github.rest(...)` or `github.graphql(...)`, so a test replaces it in one place. Never a new
  `subprocess.run(["gh", ...])`.
- **Errors are types.** `GhError` for `gh` and GitHub, `UsageError` for bad arguments; `main()`
  prints them as `{"error": ...}` and exits 3.
- **Text is built as lines, and printed once.** A section of the briefing is a generator of lines
  ([`briefing.py`](../../merge-queue/scripts/briefing.py)), so a test reads it without capturing the output.
- **Fail closed.** When the data is incomplete (a connection truncated, mergeability unknown), the
  gate skips the pull request and says why instead of guessing (`truncated` in
  [`connections.py`](../../merge-queue/scripts/connections.py)). A call that fails is an error, never
  an empty answer, unless GitHub says there is nothing this user can see (`absent` in
  [`github.py`](../../merge-queue/scripts/github.py)); one that only feeds a warning becomes a note.
- **Layered settings.** `DEFAULTS`, then `config/repos.json` (`"*"`, `"owner/*"`, `"owner/repo"`),
  then the flags (`load_config` in [`settings.py`](../../merge-queue/scripts/settings.py)). A key or a
  value of the file that `DEFAULTS` and `CHOICES` don't explain is an error.
- **JSON for the agent, text for the user.** `status` prints JSON by default and a briefing with
  `--format brief`; the agent acts on the JSON.

## Anti-patterns (do not copy)

None known. When one turns up, name it here until it is fixed, so nobody copies it.
