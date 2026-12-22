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

Run before opening the pull request:

```bash
python3 -m unittest discover -s merge-queue/tests
git diff -U0 origin/main... | grep -P '^\+(?!\+\+).*(\x{2014}|\s\x{2013}\s)'   # rule 14, on the lines you wrote: prints nothing when clean
```

## The `main` branch

Pull requests merge into `main` by squash only. The `main` ruleset requires one approving review,
every review thread resolved, and the Copilot code review; code scanning (CodeQL) and code quality
run on it. Antonio merges every pull request by hand. There is no CI workflow yet.
