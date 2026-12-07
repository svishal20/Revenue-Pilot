"""
Action-type exception rules for the Phase 7 policy engine.

`Policy.allowed_actions` / `Policy.blocked_actions` are an allowlist and
blocklist layered independently on top of every numeric guardrail in
`engine.py`:

- `blocked_actions` non-empty: any listed `PolicyActionType` value is
  ALWAYS denied for this merchant, regardless of how conservative the
  rest of a proposed action's numbers are (discount, cost, segment,
  ...). This is a blanket kill switch per action type.
- `allowed_actions` non-empty: acts as a strict allowlist -- only a
  listed type may proceed to the numeric guardrail checks at all.
  Empty means "no allowlist restriction" (every `PolicyActionType` is
  a candidate), symmetric with `Policy.allowed_segments`.

A type can appear in both lists at once; `blocked_actions` always wins.
"""
from app.models.enums import PolicyActionType
from app.models.policy import Policy


def check_action_type_exception(policy: Policy, action_type: PolicyActionType) -> str | None:
    """Returns a human-readable DENY reason, or None if this action type is not excepted."""
    blocked = policy.blocked_actions or []
    if action_type.value in blocked:
        return f"Action type '{action_type.value}' is blocked by this merchant's policy."

    allowed = policy.allowed_actions or []
    if allowed and action_type.value not in allowed:
        return f"Action type '{action_type.value}' is not in this merchant's allowed-action list."

    return None
