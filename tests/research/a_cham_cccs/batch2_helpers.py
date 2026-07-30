from benchmarks.a_cham_cccs_v1.generators.semantic_small import generate_semantic_small
from fire_agent_demo.research.a_cham_cccs.behavioural.abstraction import build_gcsi
from fire_agent_demo.research.a_cham_cccs.behavioural.rfec import build_rfec
from fire_agent_demo.research.a_cham_cccs.certificate.features import extract_certificate_features
from fire_agent_demo.research.a_cham_cccs.context.compiler import compile_context
from fire_agent_demo.research.a_cham_cccs.open_product.transitions import build_open_product
from fire_agent_demo.research.a_cham_cccs.oracle.exhaustive import ExhaustiveGlobalOracle


def instance_for(scenario: str):
    return next(
        instance
        for instance, manifest in generate_semantic_small(count=50)
        if manifest.scenario == scenario
    )


def batch2_pipeline(scenario: str = "single_context"):
    instance = instance_for(scenario)
    product = build_open_product(
        tuple(compile_context(item) for item in instance.programs),
        extract_certificate_features(instance.initial_certificate),
        instance.rules,
    )
    rfec = build_rfec(product)
    gcsi = build_gcsi(rfec)
    oracle = ExhaustiveGlobalOracle(
        programs=instance.programs,
        initial_certificate=instance.initial_certificate,
        rules=instance.rules,
    ).run()
    return instance, rfec, gcsi, oracle
