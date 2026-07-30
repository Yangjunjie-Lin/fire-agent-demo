"""Reference construction of U_S = A_S^ctx || C_S^beta."""

from __future__ import annotations

from collections import deque

from ..certificate.features import CertificateFeatureClass
from ..certificate.transitions import (
    CertificateTransitionRule,
    apply_feature_rule,
    feature_rule_applicable,
)
from ..context.arena import ContextArena
from ..errors import OpenProductError
from .model import (
    ContextStateKey,
    OpenProduct,
    OpenProductState,
    OpenProductTransition,
)


def _matching_rules(
    arenas: tuple[ContextArena, ...], rules: tuple[CertificateTransitionRule, ...]
) -> dict[object, CertificateTransitionRule]:
    by_key = {}
    for rule in rules:
        if rule.edge_key in by_key:
            raise OpenProductError(f"ambiguous certificate rules for {rule.edge_key}")
        by_key[rule.edge_key] = rule
    missing = {
        edge.edge_key
        for arena in arenas
        for edge in arena.transitions
        if edge.edge_key not in by_key
    }
    if missing:
        raise OpenProductError(f"context edges without certificate semantics: {len(missing)}")
    return by_key


def _feature_closure(
    initial: CertificateFeatureClass,
    arenas: tuple[ContextArena, ...],
    by_key: dict[object, CertificateTransitionRule],
) -> frozenset[CertificateFeatureClass]:
    labelled_payloads = {
        (edge.edge_key, edge.payload)
        for arena in arenas
        for edge in arena.transitions
    }
    queue = deque([initial])
    features = {initial}
    while queue:
        source = queue.popleft()
        for edge_key, payload in labelled_payloads:
            rule = by_key[edge_key]
            if not feature_rule_applicable(source, rule, payload):
                continue
            target = apply_feature_rule(source, rule, payload)
            if target not in features:
                features.add(target)
                queue.append(target)
    return frozenset(features)


def build_open_product(
    arenas: tuple[ContextArena, ...],
    initial_certificate_class: CertificateFeatureClass,
    rules: tuple[CertificateTransitionRule, ...],
) -> OpenProduct:
    """Build the finite open product while retaining every context/resource coordinate."""

    if not arenas:
        raise OpenProductError("at least one context arena is required")
    if len({item.context_id for item in arenas}) != len(arenas):
        raise OpenProductError("context arena IDs must be unique")
    by_key = _matching_rules(arenas, rules)
    features = _feature_closure(initial_certificate_class, arenas, by_key)
    states = {
        OpenProductState(
            context_state=ContextStateKey(arena.context_id, state.control_state),
            resource_state=state.resources,
            certificate_class=feature,
        )
        for arena in arenas
        for state in arena.states
        for feature in features
    }
    initial_states = {
        OpenProductState(
            context_state=ContextStateKey(arena.context_id, arena.initial_state.control_state),
            resource_state=arena.initial_state.resources,
            certificate_class=initial_certificate_class,
        )
        for arena in arenas
    }
    transitions = set()
    for arena in arenas:
        for edge in arena.transitions:
            rule = by_key[edge.edge_key]
            for feature in features:
                if not feature_rule_applicable(feature, rule, edge.payload):
                    continue
                source = OpenProductState(
                    context_state=ContextStateKey(arena.context_id, edge.source.control_state),
                    resource_state=edge.source.resources,
                    certificate_class=feature,
                )
                target = OpenProductState(
                    context_state=ContextStateKey(arena.context_id, edge.target.control_state),
                    resource_state=edge.target.resources,
                    certificate_class=apply_feature_rule(feature, rule, edge.payload),
                )
                if source not in states or target not in states:
                    raise OpenProductError("open-product transition escaped the finite state space")
                transitions.add(
                    OpenProductTransition(
                        source=source,
                        target=target,
                        edge_key=edge.edge_key,
                        payload=edge.payload,
                        context_transition_id=edge.transition_id,
                        certificate_rule_id=rule.rule_id,
                    )
                )
    return OpenProduct(
        states=frozenset(states),
        initial_states=frozenset(initial_states),
        transitions=frozenset(transitions),
    )


__all__ = ["build_open_product"]

