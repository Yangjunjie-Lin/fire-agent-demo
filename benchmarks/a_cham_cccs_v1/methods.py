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
from fire_agent_demo.research.a_cham_cccs.oracle.observation_projection import (
    project_concrete_configuration,
    project_concrete_transition,
)
from fire_agent_demo.research.a_cham_cccs.oracle.reference_projection import (
    project_reference_state,
    project_reference_transition,
)

from .contracts import MethodPrediction
from .behavioural import (
    BehaviouralPrediction,
    cart_prediction,
    source_context_prediction,
)
from .semantics import relation_digest


METHOD_REGISTRY = {
    "A-CHAM-CCCS-Reference": {
        "implementation_fidelity": "REFERENCE_SEMANTIC_CORE",
        "formal_algorithm_reproduction": False,
        "paper_baseline_eligible": False,
        "scope": "bounded Batch 1 open-product semantic core",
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
    "A-CHAM-CCCS-CART": {
        "implementation_fidelity": "BOUNDED_OWNER_INDEXED_CART",
        "formal_algorithm_reproduction": False,
        "paper_baseline_eligible": False,
        "scope": "bounded Batch 2 RFEC/GCSI/CART differential implementation",
    },
    "A-CHAM-CCCS-Context-Testing-Oracle": {
        "implementation_fidelity": "BOUNDED_SOURCE_CONTEXT_ORACLE",
        "formal_algorithm_reproduction": False,
        "paper_baseline_eligible": False,
        "scope": "bounded independent L_Ctx^FRPC contextual testing oracle",
    },
}


def _prediction(instance: SmallSemanticInstance, method_id: str, states, transitions):
    states = tuple(states)
    transitions = tuple(transitions)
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
            instance,
            method_id,
            (project_concrete_configuration(item) for item in result.concrete_states),
            (project_concrete_transition(item) for item in result.concrete_transitions),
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
            (project_reference_state(item) for item in universal_reachability(product)),
            (project_reference_transition(item) for item in reachable_transitions(product)),
        )
    if method_id == "A-CHAM-CCCS-Factorised":
        raise NotImplementedError("joint and two-slice factorisation are not implemented")
    raise KeyError(f"unknown CCCS method: {method_id}")


def predict_behavioural(
    instance: SmallSemanticInstance, method_id: str
) -> BehaviouralPrediction:
    if method_id == "A-CHAM-CCCS-CART":
        return cart_prediction(instance)
    if method_id == "A-CHAM-CCCS-Context-Testing-Oracle":
        return source_context_prediction(instance)
    raise KeyError(f"unknown behavioural CCCS method: {method_id}")


__all__ = ["METHOD_REGISTRY", "predict", "predict_behavioural"]
