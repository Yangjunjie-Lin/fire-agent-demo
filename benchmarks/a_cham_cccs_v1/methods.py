"""Independent oracle and reference methods with a common Gold-blind input."""

from __future__ import annotations

from fire_agent_demo.research.a_cham_cccs.certificate.features import (
    extract_certificate_features,
)
from fire_agent_demo.research.a_cham_cccs.context.compiler import compile_context
from fire_agent_demo.research.a_cham_cccs.examples import SmallSemanticInstance
from fire_agent_demo.research.a_cham_cccs.open_product.reachability import (
    reachable_transitions,
    universal_reachability,
)
from fire_agent_demo.research.a_cham_cccs.open_product.transitions import build_open_product
from fire_agent_demo.research.a_cham_cccs.oracle.exhaustive import ExhaustiveGlobalOracle

from .contracts import MethodPrediction
from .semantics import relation_digest


METHOD_REGISTRY = {
    "A-CHAM-CCCS-Reference": {
        "implementation_fidelity": "REFERENCE_IMPLEMENTATION",
        "formal_algorithm_reproduction": True,
        "paper_baseline_eligible": False,
        "scope": "bounded Batch 1 semantic core only",
    },
    "A-CHAM-CCCS-Oracle": {
        "implementation_fidelity": "EXHAUSTIVE_GLOBAL_ORACLE",
        "formal_algorithm_reproduction": False,
        "paper_baseline_eligible": False,
        "scope": "bounded independent source semantics",
    },
    "A-CHAM-CCCS-Factorised": {
        "implementation_fidelity": "NOT_IMPLEMENTED",
        "formal_algorithm_reproduction": False,
        "paper_baseline_eligible": False,
        "scope": "reserved ID; joint/two-slice factors are not implemented",
    },
}


def _prediction(instance: SmallSemanticInstance, method_id: str, states, transitions):
    return MethodPrediction(
        instance_id=instance.instance_id,
        method_id=method_id,
        state_count=len(states),
        transition_count=len(transitions),
        state_digest=relation_digest(states),
        transition_digest=relation_digest(transitions),
    )


def predict(instance: SmallSemanticInstance, method_id: str) -> MethodPrediction:
    if method_id == "A-CHAM-CCCS-Oracle":
        result = ExhaustiveGlobalOracle(
            programs=instance.programs,
            initial_certificate=instance.initial_certificate,
            rules=instance.rules,
        ).run()
        return _prediction(
            instance, method_id, result.projected_states, result.projected_transitions
        )
    if method_id == "A-CHAM-CCCS-Reference":
        product = build_open_product(
            tuple(compile_context(item) for item in instance.programs),
            extract_certificate_features(instance.initial_certificate),
            instance.rules,
        )
        return _prediction(
            instance,
            method_id,
            universal_reachability(product),
            reachable_transitions(product),
        )
    if method_id == "A-CHAM-CCCS-Factorised":
        raise NotImplementedError("joint and two-slice factorisation are not implemented")
    raise KeyError(f"unknown CCCS method: {method_id}")


__all__ = ["METHOD_REGISTRY", "predict"]

