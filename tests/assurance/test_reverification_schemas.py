from __future__ import annotations

import json
from pathlib import Path

from jsonschema import Draft202012Validator

from fire_agent_demo.runtime.assurance.reverification import (
    SelectiveReverificationService,
    StrictCertificateReusePolicy,
    build_verification_cache_key,
)
from tests.assurance.reverification_fixtures import (
    REVERIFY_TIME,
    compile_base,
    make_bundle,
    recorded_authority,
)


SCHEMA_ROOT = Path("schemas/reverification_v1")


def _validator(name: str) -> Draft202012Validator:
    schema = json.loads((SCHEMA_ROOT / name).read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    return Draft202012Validator(schema)


def test_reverification_schemas_validate_real_contract_outputs(assurance_db):
    base = compile_base(assurance_db)
    old = make_bundle(base)
    new = make_bundle(base, target=True)
    outcome = SelectiveReverificationService(clock=lambda: REVERIFY_TIME).run(
        old_bundle=old,
        new_bundle=new,
        authority=recorded_authority(),
        persist=False,
    )
    decision = StrictCertificateReusePolicy(clock=lambda: REVERIFY_TIME).evaluate(
        source_certificate=next(
            item for item in old.certificates if item.action_id == "ACT_PREPARE"
        ),
        old_bundle=old,
        new_bundle=new,
        semantic_diff=outcome.semantic_diff,
    )
    source = next(item for item in old.certificates if item.action_id == "ACT_PREPARE")
    key = build_verification_cache_key(
        new,
        action_id="ACT_PREPARE",
        verifier_name=source.verifier_name,
        verifier_version=source.verifier_version,
    )
    values = {
        "semantic_diff.schema.json": outcome.semantic_diff.to_dict(),
        "reverification_scope.schema.json": outcome.scope.to_dict(),
        "reuse_decision.schema.json": decision.to_dict(),
        "cache_key.schema.json": key.to_dict(),
        "incremental_result.schema.json": outcome.result.to_dict(),
        "full_result.schema.json": outcome.full_result.to_dict(),
        "equivalence.schema.json": outcome.equivalence.to_dict(),
    }
    for name, value in values.items():
        _validator(name).validate(value)


def test_all_reverification_schemas_are_valid_draft_2020_12():
    names = {item.name for item in SCHEMA_ROOT.glob("*.schema.json")}
    assert names == {
        "semantic_diff.schema.json",
        "reverification_scope.schema.json",
        "reuse_decision.schema.json",
        "cache_key.schema.json",
        "incremental_result.schema.json",
        "full_result.schema.json",
        "equivalence.schema.json",
        "run.schema.json",
    }
    for name in names:
        _validator(name)
