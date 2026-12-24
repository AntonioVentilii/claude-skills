# merge-queue: how to use it

A merge queue for repos without GitHub's: it takes your open PRs into the
repo's default branch (`main`, `master`, …), oldest first, **one at a time**.
For each one it checks the PR can go, brings it up to date with the default
branch, waits for CI, then merges it. It always shows a briefing first, then
waits for your go-ahead (unless you said "go, don't ask").

Run it **inside the repo's folder** (its clone), in a Claude Code chat.

## Examples

| You type | What happens |
|---|---|
| `/merge-queue` | Your open PRs into the default branch, oldest first. Briefing first, then it waits for your go-ahead. |
| `/merge-queue dry run` | Briefing only: what it would do and why. Nothing is changed. |
| `/merge-queue #12 #15` | Only those PRs, in that order. |
| `/merge-queue all` | Everyone's PRs, not only yours. |
| `/merge-queue @alice,@bob` | Only the PRs of those people. |
| `/merge-queue no copilot` | Don't check Copilot reviews in this run. |
| `/merge-queue copilot required` | Every PR must have a Copilot review, even if the repo rarely uses it. |
| `/merge-queue update with rebase` | Bring PRs up to date with *Update with rebase* instead of GitHub's default merge commit. |
| `/merge-queue don't update` | Merge PRs without bringing them up to date first. |
| `/merge-queue merge commit` | Merge with a merge commit instead of squash (if the repo allows it). |
| `/merge-queue go, don't ask` | Skip the wait for your go-ahead after the briefing. |
| `/merge-queue help` | This page. |

You can also just say it in words: "fai girare la merge queue", "mergia le
mie PR", "run the queue on #12 and #15, dry run".

## What a PR needs to go

1. Ready for review: not a draft, no `do-not-merge` / `wip` / `hold` label or `[WIP]` title.
2. Its Copilot review has arrived and is handled (when the repo uses Copilot):
   - 🟢 green: every Copilot thread resolved;
   - 🔵 blue: threads resolved, and **you** confirm the comments after it resolve it (it asks, with links);
   - 🟡 yellow: every Copilot thread resolved. If it has no inline threads, it
     works like blue: it asks you to confirm.

   The skill never requests a Copilot review for you.
3. The approvals the branch rules require; no open "changes requested".
4. No merge conflicts.
5. After the update, every check green.

A PR that fails any of these is **skipped with the reason**, never fixed.
Release PRs and PRs into other branches are left out.

## During the run

- It only touches the PRs you approved in the briefing, as they were then.
- If someone pushes new code to one of them mid-run, that PR is skipped.
- If someone else merges one, it's reported.
- It never uses `--admin`, never force-pushes, never rebases locally.

At the end you get a report: what was merged, what was skipped and why, what to do to unblock it, and what changed around the queue while it ran.

## Per-repo settings

Lasting preferences for a repo go in `merge-queue/config/repos.json` in the
claude-skills clone (or just tell Claude "in this repo we never use Copilot"
and it offers to save it). Where a row lists the values, the first is the
default; the defaults of the lists and of the three parts of `release` are in
`DEFAULTS`, in `merge-queue/scripts/settings.py`:

| Key | Values | What it sets |
|---|---|---|
| `author` | `me`, `all`, list of logins | Whose PRs go in the queue. |
| `copilot` | `auto`, `required`, `off` | Whether a Copilot review is needed; `auto` looks at whether the repo uses it. |
| `update` | `merge`, `rebase`, `none` | How a PR behind is updated: GitHub's *Update branch* with a merge commit, *Update with rebase*, or not at all. |
| `method` | `squash`, `merge`, `rebase` | How PRs are merged, if the repo allows it. |
| `auto_merge` | `false`, `true` | Merge directly once green, or use GitHub's auto-merge. |
| `rebase_fallback` | `merge`, `skip` | With `update: rebase`, what to do when a rebase can't work: merge the base in instead (only with squash merges), or skip the PR. |
| `wait_timeout_minutes` | `45` | How long to wait for the CI of one PR. |
| `exclude_labels` | list of labels | Labels that hold a PR back, like `do-not-merge`, `wip`, `hold`. |
| `exclude_title_patterns` | list of regular expressions | Titles that hold a PR back, like `[WIP]`. |
| `release` | `branches`, `labels`, `titles` | What marks a release PR, which is always left out. |
| `addressing_bots` | list of logins | Bots whose comments can count as an answer to a Copilot review. |

A key or a value the script doesn't know is refused with an error, so a typo
never switches a check off. Keys that start with `_` are notes.

Example, for a repo without Copilot that uses merge commits:

```json
{ "repos": { "owner/repo": { "copilot": "off", "method": "merge" } } }
```
