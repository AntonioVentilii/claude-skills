# Reusability

What already exists, so nobody writes it twice. Skills do not share code or files with each other
(each is installed alone, [`structure.md`](./structure.md)): the catalog is per skill. When two skills
need the same thing, each holds its copy, and the copies say the same thing.

## Shared shapes, every skill

| What | Where | One line |
| ---- | ----- | -------- |
| Help section | `## Help` in each `SKILL.md` | Shows `references/help.md` in the user's language and stops |
| Help page | `<skill>/references/help.md` | What the skill does, and a "You type / What happens" table |

## merge-queue: [`scripts/`](../../merge-queue/scripts/)

| Module | Name | One line |
| ------ | ---- | -------- |
| [`github.py`](../../merge-queue/scripts/github.py) | `gh(args, check=)` | Runs `gh`, raises `GhError` on failure |
| | `graphql(query, repo, **vars)` | One GraphQL call, typed variables, raises on `errors` |
| | `rest(path)` | One REST GET, returns `(ok, data or message)` |
| | `off_plan(message)`, `nothing_to_see(message)` | Whether a failed `rest` says that the plan lacks the feature, or that this user has nothing to see there |
| | `current_repo()` | `owner/repo` of the current clone |
| [`pull_requests.py`](../../merge-queue/scripts/pull_requests.py) | `open_prs(repo)` | Every open pull request, few fields |
| | `fetch_repo(repo, numbers)`, `fetch_one(repo, n)` | Pull requests with every field the gates read (`PR_FIELDS`) |
| [`commits.py`](../../merge-queue/scripts/commits.py) | `base_membership`, `in_history`, `behind_by` | Where a commit sits against the base |
| | `merge_check(sha, parents, cwd)`, `make_merge_checker(repo)` | Redo a merge locally to tell a clean one from one edited by hand |
| [`settings.py`](../../merge-queue/scripts/settings.py) | `DEFAULTS`, `CHOICES` | Built-in settings; the values of those that take one of a few |
| | `load_config(repo, path)`, `deep_merge(a, b)`, `apply_cli_overrides(cfg, args)` | Settings for one repository, checked and layered |
| | `who_is_me(author, viewer)` | `me` in a list of authors, as the login it stands for |
| [`arguments.py`](../../merge-queue/scripts/arguments.py) | `parse_numbers`, `parse_heads`, `parse_confirmed`, `repo_name`, `commit_sha`, `UsageError` | The repository, the commit, the PR numbers and the `N=value` pairs of the command line |
| [`briefing.py`](../../merge-queue/scripts/briefing.py) | `brief_lines(out)` | The briefing as lines, one function per section |
| | `why_text`, `plan_text`, `update_phrase` | The cells of the plan table |
| | `COLOR` | Copilot verdict to its emoji |
| [`table.py`](../../merge-queue/scripts/table.py) | `table_lines(out)` | The plain table of `--format table`, as lines |
| [`status.py`](../../merge-queue/scripts/status.py) | `read_status(args)` | Everything `status` prints, as one JSON-ready dictionary |
| [`relations.py`](../../merge-queue/scripts/relations.py) | `note_dependents`, `note_overlaps` | Stacked pull requests; pull requests touching the same files |
| [`waiting.py`](../../merge-queue/scripts/waiting.py) | `wait_checks(args)`, `wait_merged(args)` | Poll until CI is settled, or the merge landed; a report and an exit code |
| [`gates.py`](../../merge-queue/scripts/gates.py) | `evaluate_pr(pr, ctx)` | Every gate for one pull request, in order, and its `next` |
| | `ACTIONABLE` | The `next` values of a pull request that can still merge |
| | `exclusion(pr, ctx)` | Why a pull request is not part of the queue, or `None` |
| | `is_release_pr(pr, cfg)`, `rebase_risk(pr)` | Why a pull request is a release one; why a rebase would conflict |
| [`copilot.py`](../../merge-queue/scripts/copilot.py) | `eval_copilot(pr, ctx)`, `copilot_verdict(body)` | The Copilot gate; green, blue, yellow or none |
| | `is_copilot(actor)`, `is_addressing_author(actor, cfg)` | Who wrote what |
| | `commits_after_review`, `own_commits`, `after_review_text`, `unseen_by_copilot` | Commits pushed after a Copilot review, and how they are told |
| | `BLOCKING` | The statuses of the gate that keep a pull request out of the run |
| | `repo_uses_copilot(repo, prs)` | Whether Copilot reviews in this repository |
| [`approvals.py`](../../merge-queue/scripts/approvals.py) | `eval_approvals(pr, rules)` | The approvals gate |
| [`checks.py`](../../merge-queue/scripts/checks.py) | `checks_summary(pr, required)`, `CHECK_OK` | Failing, pending and passed checks of the head |
| [`rules.py`](../../merge-queue/scripts/rules.py) | `fetch_rules(repo, base)` | Rulesets and classic protection merged into one summary |
| | `choose_method(meta, rules, preferred)` | The merge method the repository allows |
| [`heads.py`](../../merge-queue/scripts/heads.py) | `classify_head_change`, `apply_head_change` | Whether a head moved since the approved briefing, and how |
| | `diff_heads(before, now)` | Heads moved, pull requests opened or closed |
| [`connections.py`](../../merge-queue/scripts/connections.py) | `nodes(conn)`, `truncated(conn)` | Items of a GraphQL connection; whether it was cut short |
| | `ts(stamp)`, `login(actor)`, `is_merge(commit)` | A timestamp as `datetime`; an actor's login; whether a commit is a merge |

## merge-queue: [`tests/support.py`](../../merge-queue/tests/support.py)

| Name | One line |
| ---- | -------- |
| `pr(**changes)`, `reviewed(body, **changes)` | A green, mergeable pull request; the same with one Copilot review |
| `review(body, ...)`, `comment(...)`, `thread(resolved=)` | A review, a comment, a thread Copilot opened |
| `GREEN`, `BLUE`, `YELLOW` | Copilot review bodies of each verdict |
| `conn(*items)` | A GraphQL connection |
| `check_run(conclusion)`, `head_checks(contexts, state)` | A check; the `commits` of a head with these checks |
| `commit(oid, *parents)`, `pr_commits(*items)`, `carried(*prs)` | The commits of a pull request |
| `merge_commit(base)`, `plain_commit(message)`, `MAIN_MERGED_IN` | Commits as the REST compare lists them |
| `ctx(cfg, **changes)` | The context `evaluate_pr` takes |
| `run_status(prs, fmt, **answers)`, `status_json(...)`, `by_number(out)`, `row(text, n)` | A whole `status` run; `Answers` lists what can be replaced |
| `run_main(*argv)` | Exit code and output of the script |
| `CP`, `ME`, `BOB`, `CODECOV`, `CLAUDE` | Actors |

The modules under test come from [`context.py`](../../merge-queue/tests/context.py), which makes
`scripts/` importable.

## prototype-to-app-port

| File | One line |
| ---- | -------- |
| [`references/project-profile-TEMPLATE.md`](../../prototype-to-app-port/references/project-profile-TEMPLATE.md) | Start of a new project profile |
| [`references/agent-prompt-template.md`](../../prototype-to-app-port/references/agent-prompt-template.md) | The brief for one sub-agent |
| [`assets/tracker-template.md`](../../prototype-to-app-port/assets/tracker-template.md) | The living tracker of a port |
| [`assets/kickoff-template.md`](../../prototype-to-app-port/assets/kickoff-template.md) | The kickoff of a port |

## The quality gate: [`.github/scripts/`](../../.github/scripts/)

| File | One line |
| ---- | -------- |
| [`check_limits.py`](../../.github/scripts/check_limits.py) | Line limits and the dash rule, against a baseline that only shrinks |
| [`check_skills.py`](../../.github/scripts/check_skills.py) | Every skill has its frontmatter, `## Help`, help page and install line |

## sapiens

Only its `SKILL.md` and help page.
