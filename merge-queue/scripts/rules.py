"""What GitHub enforces on the base branch, and which merge methods are left."""

from __future__ import annotations

from typing import Any

import github

# Rule types about creating, deleting or force-pushing the branch itself:
# they never affect merging a PR, so listing them is noise.
IRRELEVANT_RULES = {"creation", "deletion", "non_fast_forward"}
MODELLED_PR_PARAMETERS = {
    "required_approving_review_count",
    "require_code_owner_review",
    "required_review_thread_resolution",
    "allowed_merge_methods",
}


def _require_approvals(rules: dict[str, Any], count: int | None) -> None:
    rules["required_approvals"] = max(rules["required_approvals"], count or 0)


def _add_pull_request_rule(rules: dict[str, Any], p: dict[str, Any]) -> None:
    _require_approvals(rules, p.get("required_approving_review_count"))
    rules["code_owner_review"] |= bool(p.get("require_code_owner_review"))
    rules["thread_resolution"] |= bool(p.get("required_review_thread_resolution"))
    for name, value in p.items():
        if name not in MODELLED_PR_PARAMETERS and value not in (None, False, 0, [], ""):
            rules["other"].append(f"pull_request.{name}" + ("" if value is True else f"={value}"))
    methods = p.get("allowed_merge_methods")
    if methods:
        before = rules["allowed_methods"]
        rules["allowed_methods"] = sorted(set(methods) if before is None else set(methods) & set(before))


def _add_rule(rules: dict[str, Any], kind: str | None, p: dict[str, Any]) -> None:
    if kind == "pull_request":
        _add_pull_request_rule(rules, p)
    elif kind == "required_status_checks":
        rules["strict_up_to_date"] |= bool(p.get("strict_required_status_checks_policy"))
        rules["required_checks"] += [c.get("context") for c in p.get("required_status_checks", [])]
    elif kind == "required_linear_history":
        rules["linear_history"] = True
    elif kind == "merge_queue":
        rules["merge_queue"] = True
    elif kind == "copilot_code_review":
        rules["copilot_review"] = {
            "review_on_push": bool(p.get("review_on_push")),
            "review_drafts": bool(p.get("review_draft_pull_requests")),
        }
    elif kind and kind not in IRRELEVANT_RULES:
        rules["other"].append(kind)


def _add_protection(rules: dict[str, Any], protection: dict[str, Any]) -> None:
    def part(name: str) -> dict[str, Any]:
        return protection.get(name) or {}

    reviews, checks = part("required_pull_request_reviews"), part("required_status_checks")
    _require_approvals(rules, reviews.get("required_approving_review_count"))
    rules["code_owner_review"] |= bool(reviews.get("require_code_owner_reviews"))
    rules["strict_up_to_date"] |= bool(checks.get("strict"))
    rules["required_checks"] += checks.get("contexts") or []
    rules["thread_resolution"] |= bool(part("required_conversation_resolution").get("enabled"))
    rules["linear_history"] |= bool(part("required_linear_history").get("enabled"))


# How GitHub says that there is no classic protection. Any other refusal is about
# who is asking: only an admin can read it.
NO_PROTECTION = ("Branch not protected", github.NOT_ON_THIS_PLAN)


def _read(path: str, *, admins_only: bool = False) -> tuple[Any, str]:
    """(data, ""), or (None, what GitHub said) when there is nothing to see, or
    nothing that anyone but an admin may see."""
    ok, data = github.rest(path)
    if ok:
        return data, ""
    said = str(data)
    # Everyone who can read the repository can read its rulesets: only the plan
    # explains their absence.
    if github.off_plan(said) or (admins_only and github.nothing_to_see(said)):
        return None, said
    raise github.GhError(f"can't read the rules of the base branch: {said}")


def fetch_rules(repo: str, base: str) -> dict[str, Any]:
    """Merge rulesets + classic branch protection into one summary. On private
    repos without a paid plan neither exists, and that is fine; not being able
    to read them is an error."""
    rules: dict[str, Any] = {
        "required_approvals": 0,
        "code_owner_review": False,
        "thread_resolution": False,
        "strict_up_to_date": False,
        "required_checks": [],
        "linear_history": False,
        "allowed_methods": None,
        "merge_queue": False,
        "sources": [],
        "copilot_review": None,  # ruleset that has GitHub request Copilot reviews
        "protection_hidden": False,  # classic protection may exist, but this user can't read it
        "other": [],  # rules GitHub enforces that the queue doesn't model itself
    }
    rulesets, _ = _read(f"repos/{repo}/rules/branches/{base}?per_page=100")
    if rulesets:
        rules["sources"].append("rulesets")
        for r in rulesets:
            _add_rule(rules, r.get("type"), r.get("parameters") or {})
    protection, said = _read(f"repos/{repo}/branches/{base}/protection", admins_only=True)
    rules["protection_hidden"] = bool(said) and not any(none in said for none in NO_PROTECTION)
    if protection:
        rules["sources"].append("branch-protection")
        _add_protection(rules, protection)
    rules["required_checks"] = sorted({c for c in rules["required_checks"] if c})
    rules["other"] = sorted(set(rules["other"]))
    return rules


def choose_method(meta: dict[str, Any], rules: dict[str, Any], preferred: str) -> tuple[str | None, str]:
    """The merge method to use, and why; None when the repository allows none."""
    settings = {"squash": "squashMergeAllowed", "rebase": "rebaseMergeAllowed", "merge": "mergeCommitAllowed"}
    by_rule = rules.get("allowed_methods")
    allowed = [
        method
        for method, setting in settings.items()
        if meta.get(setting)
        and not (method == "merge" and rules.get("linear_history"))
        and (by_rule is None or method in by_rule)
    ]
    if not allowed:
        return None, "no merge method allowed by repo settings/rules"
    if preferred in allowed:
        return preferred, f"{preferred} (preferred)"
    return allowed[0], f"{allowed[0]} (preferred `{preferred}` not allowed here; allowed: {', '.join(allowed)})"
