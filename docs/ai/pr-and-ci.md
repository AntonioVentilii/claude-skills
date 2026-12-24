# Pull requests and CI

One purpose per pull request, started from `main` and in parallel rather than stacked: rules 2
(scoped) and 3 (parallel, not stacked) of the [code standard](./code-standard.md).

## Title

An imperative sentence that names the one purpose, as in the history: `Add merge-queue skill (merge
queue for repos without a native one)`, `Add a help page with examples to every skill`. The squash
merge adds the pull request number.

## Body

What changes and why, in a few lines, and for a skill what changes for whoever uses it. The
repository is public: nothing confidential, and no security problem
([`governance.md`](./governance.md#security)). No AI attribution, no em dash, no line that starts
with `Test:` or `Fix:`.

## Local gates

Run before opening the pull request, in a virtual environment (`duplication` also needs Node):

```bash
pip install -r .github/requirements-checks.txt
git fetch origin && make check
```

`make check` runs the same targets as CI, and each one runs on its own (`make limits`). The commands
live in the [`Makefile`](../../Makefile), the tool versions in
[`requirements-checks.txt`](../../.github/requirements-checks.txt) and in the `Makefile` for jscpd.

## CI

[`checks.yml`](../../.github/workflows/checks.yml) runs on every pull request into `main` and on every
push to it.

One job definition, `gate`, runs the targets of the `Makefile` as a matrix; a new check is a target and
an entry there:

| `make` targets | What fails them |
| -------------- | --------------- |
| `lint`, `format-check` | A ruff rule of [`pyproject.toml`](../../pyproject.toml), or unformatted code |
| `typecheck` | An error of mypy in strict mode |
| `test` | A failing test, on the oldest and the newest Python checked |
| `limits`, `skills` | A file over its line limit, a dash used as a break (rule 14), a skill without its help page or install line |
| `duplication` | Copied Python or skill text |

`checks-pass` is green only when every one of them is.

**The baseline only shrinks.** What broke a limit before the gate existed is listed in
[`limits-baseline.json`](../../.github/scripts/limits-baseline.json). When a change improves a file
listed there, lower or remove its entry in the same pull request: `make limits` fails until the counts
match. New code gets no entry, and neither ruff nor mypy has exceptions for single files.

## The `main` branch

Pull requests merge into `main` by squash only. The `main` ruleset requires `checks-pass` on a branch
up to date with `main`, a code owner review and every review thread resolved;
the Copilot code review, code scanning (CodeQL) and code quality run on it too. Antonio merges every
pull request by hand.
