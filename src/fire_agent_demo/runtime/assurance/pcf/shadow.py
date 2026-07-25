"""Read-only PCF shadow snapshot generation."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import Any, Sequence

from .adapters import AdapterMappingResult, adapt_current_actah_to_full_history
from .canonical import ProofCommitmentFrontier
from .contracts import (
    AuditLogReference,
    EnvironmentInterface,
    FrontierSelectionProvenance,
    JSONContract,
    ReleaseContract,
    ReleaseEpisode,
    canonical_json,
)
from .enums import PCFShadowStatus
from .errors import PCFError
from .history import FullCertificationHistory
from .service import compile_explicit_pcf


@dataclass(frozen=True, slots=True)
class PCFShadowSnapshot(JSONContract):
    shadow_id: str
    status: PCFShadowStatus
    full_history: FullCertificationHistory | None
    pcf: ProofCommitmentFrontier | None
    adapter_mapping: dict[str, Any]
    reason_codes: tuple[str, ...]
    real_world_execution_allowed: bool = False
    allow_persist: bool = False
    schema_version: str = "a-cham-v13-pcf-shadow-v1"

    def __post_init__(self) -> None:
        object.__setattr__(self, "status", PCFShadowStatus(self.status))
        if self.real_world_execution_allowed is not False or self.allow_persist is not False:
            raise ValueError("PCF shadow mode cannot execute or persist")


def build_pcf_shadow_snapshot(
    *,
    plan_version: Any,
    actah_graph: Any,
    certificates: Sequence[Any],
    runtime_context: Any,
    audit_log_reference: AuditLogReference,
    frontier_selection: FrontierSelectionProvenance | None = None,
    release_contract: ReleaseContract | None = None,
    release_episode: ReleaseEpisode | None = None,
    environment_interface: EnvironmentInterface | None = None,
) -> PCFShadowSnapshot:
    """Build diagnostics only; caller business objects are never mutated."""

    try:
        mapping: AdapterMappingResult[FullCertificationHistory] = (
            adapt_current_actah_to_full_history(
                plan_version=plan_version,
                actah_graph=actah_graph,
                certificates=certificates,
                runtime_context=runtime_context,
                audit_log_reference=audit_log_reference,
                release_contract=release_contract,
                release_episode=release_episode,
                environment_interface=environment_interface,
            )
        )
        history = mapping.mapped_object
        pcf = compile_explicit_pcf(history, frontier_selection) if frontier_selection else None
        status = PCFShadowStatus.PCF_COMPILED if pcf else PCFShadowStatus.PCF_NOT_COMPILED
        reasons = () if pcf else ("EXPLICIT_FRONTIER_SELECTION_REQUIRED",)
        digest_input = {
            "history": history.history_id,
            "selection": frontier_selection.to_dict() if frontier_selection else None,
            "status": status.value,
        }
        shadow_id = f"PCF_SHADOW_{hashlib.sha256(canonical_json(digest_input).encode('utf-8')).hexdigest()[:24].upper()}"
        return PCFShadowSnapshot(
            shadow_id=shadow_id,
            status=status,
            full_history=history,
            pcf=pcf,
            adapter_mapping=mapping.to_dict(),
            reason_codes=reasons,
        )
    except PCFError as exc:
        digest = hashlib.sha256(type(exc).__name__.encode("utf-8")).hexdigest()
        return PCFShadowSnapshot(
            shadow_id=f"PCF_SHADOW_FAILED_{digest[:24].upper()}",
            status=PCFShadowStatus.PCF_FAILED_CLOSED,
            full_history=None,
            pcf=None,
            adapter_mapping={},
            reason_codes=(type(exc).__name__, str(exc)),
        )


__all__ = ["PCFShadowSnapshot", "build_pcf_shadow_snapshot"]
