from dataclasses import replace

import pytest

from fire_agent_demo.runtime.assurance.pcf import (
    FrontierSelectionProvenance,
    FrontierSelectionSource,
    PCFContractError,
    PCFNotCompiledError,
    compile_explicit_pcf,
)


def test_missing_selection_is_not_compiled(history):
    with pytest.raises(PCFNotCompiledError, match="PCF_NOT_COMPILED"):
        compile_explicit_pcf(history, None)


def test_dangling_selection_and_unknown_lifecycle_fail_closed(history):
    selection = FrontierSelectionProvenance(
        FrontierSelectionSource.EXPLICIT_FIXTURE, "BAD_SELECTION",
        ("MISSING",), (), "negative fixture",
    )
    with pytest.raises(PCFContractError, match="dangling"):
        compile_explicit_pcf(history, selection)
    unknown = replace(history.proof_commitments[0], lifecycle=None)
    changed = replace(history, proof_commitments=(unknown,))
    selection = replace(selection, selected_commitment_ids=(unknown.commitment_id,))
    with pytest.raises(PCFContractError, match="unknown lifecycle"):
        compile_explicit_pcf(changed, selection)


def test_future_compiler_source_is_forbidden_in_batch_1():
    with pytest.raises(PCFContractError, match="unavailable"):
        FrontierSelectionProvenance(
            FrontierSelectionSource.FUTURE_COMPILER, "COMPILER", (), (), "not yet",
        )
