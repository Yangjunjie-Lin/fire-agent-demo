from dataclasses import replace

import pytest

from fire_agent_demo.runtime.assurance.pcf import (
    AuditLogReference,
    PCFContractError,
    compile_explicit_pcf,
)

from .conftest import HASH_A, selection_for


def test_audit_reference_updates_are_auditable_but_do_not_change_pcf(history, frontier):
    changed_reference = AuditLogReference("AUDIT_A", HASH_A, 0, 4, "artifact:audit/A-v2")
    changed = replace(history, audit_log_reference=changed_reference)
    assert changed.audit_log_reference != history.audit_log_reference
    assert compile_explicit_pcf(changed, selection_for(changed)).canonical_hash == frontier.canonical_hash


def test_full_audit_log_payload_is_forbidden_in_online_pcf(history):
    with pytest.raises(PCFContractError, match="audit-log"):
        replace(history, current_observable_state={"audit_log": [{"event": "display-only"}]})


def test_future_relevant_commitment_change_changes_pcf(history, frontier):
    commitment = replace(history.proof_commitments[0], supporter_id="NEW_SUPPORTER")
    changed = replace(history, proof_commitments=(commitment,))
    assert compile_explicit_pcf(changed, selection_for(changed)).canonical_hash != frontier.canonical_hash
