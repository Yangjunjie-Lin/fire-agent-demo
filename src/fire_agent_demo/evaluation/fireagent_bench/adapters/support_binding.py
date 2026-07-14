from __future__ import annotations

from typing import Any


def _list(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []


def _dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _strings(values: list[Any]) -> list[str]:
    out: list[str] = []
    for value in values:
        text = str(value or "").strip()
        if text and text not in out:
            out.append(text)
    return out


def _intersects(left: list[str], right: list[str]) -> bool:
    return bool(set(left) & set(right))


_REFRESH_DYNAMIC_STATE_TRIGGERS = frozenset(
    {
        "stale_dynamic_state",
        "dynamic_state_needed",
        "equipment_status_unknown",
    }
)


def _bind_refresh_dynamic_state(
    *,
    action_id: str,
    action_signals: list[str],
    dynamic_states: list[dict],
    state_ids: list[str],
    policies: list[str],
) -> None:
    if action_id != "refresh_dynamic_state" or not dynamic_states:
        return
    stale_states = [state for state in dynamic_states if state.get("is_stale")]
    if stale_states:
        targets = stale_states
    elif _intersects(action_signals, list(_REFRESH_DYNAMIC_STATE_TRIGGERS)):
        targets = dynamic_states
    else:
        return
    for state in targets:
        sid = str(state.get("state_id") or "")
        if sid and sid not in state_ids:
            state_ids.append(sid)
            policies.append("dynamic_state_layer.stale_state_refresh")


def _match_policy(
    supports: dict[str, Any],
    *,
    action_id: str,
    blocked_action_id: str,
    action_signals: list[str],
    action_topics: list[str],
) -> str | None:
    req_actions = _strings(_list(supports.get("required_actions")))
    blocked_actions = _strings(_list(supports.get("blocked_actions")))
    support_signals = _strings(_list(supports.get("risk_signals")))
    support_topics = _strings(_list(supports.get("evidence_topics")))

    if action_id and action_id in req_actions:
        return "supports.required_actions"
    if blocked_action_id and blocked_action_id in blocked_actions:
        return "supports.blocked_actions"
    if action_signals and _intersects(support_signals, action_signals):
        if action_topics and _intersects(support_topics, action_topics):
            return "supports.risk_signals+evidence_topics"
        if action_topics and not support_topics:
            return None
        if not action_topics:
            return "supports.risk_signals"
    return None


def _filter_support_ids(
    *,
    action_id: str,
    rule_ids: list[str],
    evidence_ids: list[str],
    state_ids: list[str],
    valid_rule_ids: set[str],
    valid_evidence_ids: set[str],
    valid_state_ids: set[str],
    diagnostics: dict,
) -> tuple[list[str], list[str], list[str]]:
    invalid_refs = diagnostics.setdefault("invalid_support_references", [])

    def _keep(field: str, values: list[str], valid: set[str]) -> list[str]:
        kept: list[str] = []
        for identifier in values:
            if identifier in valid:
                if identifier not in kept:
                    kept.append(identifier)
                continue
            entry = {
                "action_id": action_id,
                "field": field,
                "identifier": identifier,
            }
            if entry not in invalid_refs:
                invalid_refs.append(entry)
        return kept

    return (
        _keep("supporting_rule_ids", rule_ids, valid_rule_ids),
        _keep("supporting_evidence_chunk_ids", evidence_ids, valid_evidence_ids),
        _keep("supporting_state_ids", state_ids, valid_state_ids),
    )


def bind_action_supports(
    *,
    candidate_actions: list[dict],
    blocked_actions: list[dict],
    rules: list[dict],
    evidence: list[dict],
    dynamic_states: list[dict],
    diagnostics: dict,
    invent_supports: bool = False,
) -> tuple[list[dict], list[dict]]:
    """Validate or optionally invent action supports.

    By default (invent_supports=False) only keeps/filters existing supporting_*
    fields against available assets and records missing supports in diagnostics.
    When invent_supports=True, may auto-bind via policy match (legacy behavior).
    """

    bindings: list[dict[str, Any]] = []
    required_topics = _strings(_list(diagnostics.get("required_evidence_topics")))
    valid_rule_ids = {str(item.get("rule_id") or "") for item in rules if item.get("rule_id")}
    valid_evidence_ids = {
        str(item.get("chunk_id") or "") for item in evidence if item.get("chunk_id")
    }
    valid_state_ids = {
        str(item.get("state_id") or "") for item in dynamic_states if item.get("state_id")
    }

    def bind_one(action: dict[str, Any], *, blocked: bool) -> dict[str, Any]:
        action_id = "" if blocked else str(action.get("action_id") or "")
        blocked_id = str(action.get("blocked_action_id") or "") if blocked else ""
        target = action_id or blocked_id
        action_signals = _strings(
            _list(action.get("risk_signals") or action.get("triggering_risk_signals"))
        )
        action_topics = _strings(_list(action.get("required_evidence_topics"))) or required_topics

        rule_ids = _strings(_list(action.get("supporting_rule_ids")))
        evidence_ids = _strings(_list(action.get("supporting_evidence_chunk_ids")))
        state_ids = _strings(_list(action.get("supporting_state_ids")))
        has_explicit_support = bool(rule_ids or evidence_ids or state_ids)
        policies: list[str] = []

        if has_explicit_support:
            rule_ids, evidence_ids, state_ids = _filter_support_ids(
                action_id=target,
                rule_ids=rule_ids,
                evidence_ids=evidence_ids,
                state_ids=state_ids,
                valid_rule_ids=valid_rule_ids,
                valid_evidence_ids=valid_evidence_ids,
                valid_state_ids=valid_state_ids,
                diagnostics=diagnostics,
            )
            if rule_ids or evidence_ids or state_ids:
                bindings.append(
                    {
                        "action_id": target,
                        "bound_rule_ids": rule_ids,
                        "bound_evidence_chunk_ids": evidence_ids,
                        "bound_state_ids": state_ids,
                        "binding_policy": ["explicit_supports_kept"],
                    }
                )
            else:
                missing = diagnostics.setdefault("missing_supports", [])
                if target and target not in missing:
                    missing.append(target)
            action["supporting_rule_ids"] = rule_ids
            action["supporting_evidence_chunk_ids"] = evidence_ids
            action["supporting_state_ids"] = state_ids
            return action

        if not invent_supports:
            action["supporting_rule_ids"] = []
            action["supporting_evidence_chunk_ids"] = []
            action["supporting_state_ids"] = []
            missing = diagnostics.setdefault("missing_supports", [])
            if target and target not in missing:
                missing.append(target)
            return action

        for rule in rules:
            policy = _match_policy(
                _dict(rule.get("supports")),
                action_id=action_id,
                blocked_action_id=blocked_id,
                action_signals=action_signals,
                action_topics=action_topics,
            )
            rid = str(rule.get("rule_id") or "")
            if policy and rid and rid not in rule_ids:
                rule_ids.append(rid)
                policies.append(policy)

        for item in evidence:
            policy = _match_policy(
                _dict(item.get("supports")),
                action_id=action_id,
                blocked_action_id=blocked_id,
                action_signals=action_signals,
                action_topics=action_topics,
            )
            eid = str(item.get("chunk_id") or "")
            if policy and eid and eid not in evidence_ids:
                evidence_ids.append(eid)
                policies.append(policy)

        for state in dynamic_states:
            policy = _match_policy(
                _dict(state.get("supports")),
                action_id=action_id,
                blocked_action_id=blocked_id,
                action_signals=action_signals,
                action_topics=[],
            )
            sid = str(state.get("state_id") or "")
            if policy and sid and sid not in state_ids:
                state_ids.append(sid)
                policies.append(policy)

        _bind_refresh_dynamic_state(
            action_id=action_id,
            action_signals=action_signals,
            dynamic_states=dynamic_states,
            state_ids=state_ids,
            policies=policies,
        )

        action["supporting_rule_ids"] = rule_ids
        action["supporting_evidence_chunk_ids"] = evidence_ids
        action["supporting_state_ids"] = state_ids
        if rule_ids or evidence_ids or state_ids:
            bindings.append(
                {
                    "action_id": target,
                    "bound_rule_ids": rule_ids,
                    "bound_evidence_chunk_ids": evidence_ids,
                    "bound_state_ids": state_ids,
                    "binding_policy": sorted(set(policies)),
                }
            )
        else:
            missing = diagnostics.setdefault("missing_supports", [])
            if target and target not in missing:
                missing.append(target)
        return action

    out_actions = [bind_one(dict(item), blocked=False) for item in candidate_actions]
    out_blocked = [bind_one(dict(item), blocked=True) for item in blocked_actions]
    diagnostics["support_binding"] = bindings
    return out_actions, out_blocked
