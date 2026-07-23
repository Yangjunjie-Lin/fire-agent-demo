"""Transactional persistence for one complete Prompt 7 analysis and decision."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, Sequence

from ..adapters.plan_adapter import deterministic_id
from ..contracts import ASSURANCE_EVENT_SCHEMA_VERSION, AssuranceEvent, PlanVersion
from ..contracts.common import stable_hash, utc_iso
from ..graph import ACTAHGraph
from ..invalidation import InvalidationPropagationResult
from ..storage import (
    AssuranceEventRepository,
    ModeDecisionRepository,
    ModeSelectionRunRepository,
    assurance_transaction,
)
from .config import ModeSelectionConfig
from .contracts import (
    AlternativeSupport,
    AssuranceModeDecision,
    MODE_SELECTION_RUN_SCHEMA_VERSION,
    ModeSelectionRunRecord,
)
from .invariants import HardInvariantContext
from .pipeline import AssuranceModeAnalysisPipeline, ModeSelectionAnalysisBundle


@dataclass(frozen=True, slots=True)
class ModeSelectionPersistenceResult:
    analysis: ModeSelectionAnalysisBundle | None
    run_record: ModeSelectionRunRecord
    decision: AssuranceModeDecision
    assurance_events: tuple[AssuranceEvent, ...]
    already_exists: bool
    dry_run: bool


class ModeSelectionPersistenceError(RuntimeError):
    pass


class ModeSelectionService:
    def __init__(
        self,
        connection,
        *,
        clock: Callable[[], Any],
        config: ModeSelectionConfig | None = None,
        failure_hook: Callable[[str], None] | None = None,
    ) -> None:
        self.connection = connection
        self.clock = clock
        self.config = config or ModeSelectionConfig()
        self.failure_hook = failure_hook

    def _checkpoint(self, name: str) -> None:
        if self.failure_hook:
            self.failure_hook(name)

    def _event(
        self,
        *,
        decision: AssuranceModeDecision,
        plan: PlanVersion,
        event_type: str,
        payload: dict[str, Any],
        occurred_at: str,
    ) -> AssuranceEvent:
        identity = {
            "decision_id": decision.decision_id,
            "event_type": event_type,
            "payload": payload,
        }
        return AssuranceEvent(
            assurance_event_id=deterministic_id("AEVENT", identity),
            scene_id=plan.scene_id,
            incident_id=plan.incident_id,
            plan_id=plan.plan_id,
            plan_version_id=plan.plan_version_id,
            certificate_id=None,
            dependency_id=None,
            event_type=event_type,
            event_payload=payload,
            triggered_by="canonical_a_cham_assurance_mode_selector",
            occurred_at=occurred_at,
            schema_version=ASSURANCE_EVENT_SCHEMA_VERSION,
            created_at=occurred_at,
            updated_at=occurred_at,
            source="canonical_a_cham_assurance_mode_selector",
            provenance={
                "decision_id": decision.decision_id,
                "propagation_run_id": decision.propagation_run_id,
            },
            metadata={},
        )

    def _events(
        self,
        analysis: ModeSelectionAnalysisBundle,
        plan: PlanVersion,
        now: str,
    ) -> tuple[AssuranceEvent, ...]:
        decision = analysis.decision
        return (
            self._event(
                decision=decision,
                plan=plan,
                event_type="MODE_SELECTION_STARTED",
                payload={"propagation_run_id": decision.propagation_run_id},
                occurred_at=now,
            ),
            self._event(
                decision=decision,
                plan=plan,
                event_type="CUT_ANALYSIS_COMPLETED",
                payload={"analysis_hash": analysis.cut_analysis.analysis_hash},
                occurred_at=now,
            ),
            self._event(
                decision=decision,
                plan=plan,
                event_type="DOMINATOR_ANALYSIS_COMPLETED",
                payload={"analysis_hash": analysis.dominator_analysis.analysis_hash},
                occurred_at=now,
            ),
            self._event(
                decision=decision,
                plan=plan,
                event_type="LOCAL_FEASIBILITY_ANALYZED",
                payload={
                    "analysis_hash": analysis.local_feasibility.analysis_hash,
                    "status": analysis.local_feasibility.feasibility_status,
                },
                occurred_at=now,
            ),
            self._event(
                decision=decision,
                plan=plan,
                event_type="HARD_INVARIANT_ANALYZED",
                payload={
                    "analysis_hash": analysis.hard_invariants.analysis_hash,
                    "immediate_block_required": analysis.hard_invariants.immediate_block_required,
                },
                occurred_at=now,
            ),
            self._event(
                decision=decision,
                plan=plan,
                event_type=f"MODE_SELECTED_{decision.selected_mode}",
                payload={
                    "decision_hash": decision.decision_hash,
                    "decision_status": decision.decision_status,
                    "reason_codes": list(decision.reason_codes),
                },
                occurred_at=now,
            ),
        )

    def analyze_and_persist(
        self,
        *,
        propagation_result: InvalidationPropagationResult,
        graph: ACTAHGraph,
        plan_version: PlanVersion,
        target_ids: Sequence[str] = (),
        declared_alternatives: Sequence[AlternativeSupport] = (),
        hard_invariant_context: HardInvariantContext | None = None,
        dry_run: bool = False,
    ) -> ModeSelectionPersistenceResult:
        existing = ModeSelectionRunRepository(self.connection).get_by_identity(
            propagation_run_id=propagation_result.propagation_run_id,
            graph_fingerprint=graph.fingerprint(),
            selector_version=self.config.selector_version,
            config_hash=self.config.config_hash(),
        )
        if existing is not None:
            decision = ModeDecisionRepository(self.connection).get(existing.decision_id)
            if decision is None:
                raise ModeSelectionPersistenceError("mode run exists without decision")
            return ModeSelectionPersistenceResult(
                analysis=None,
                run_record=existing,
                decision=decision,
                assurance_events=(),
                already_exists=True,
                dry_run=False,
            )
        now = utc_iso(self.clock())
        analysis = AssuranceModeAnalysisPipeline(self.config).analyze(
            propagation_result=propagation_result,
            graph=graph,
            plan_version=plan_version,
            target_ids=target_ids,
            declared_alternatives=declared_alternatives,
            hard_invariant_context=hard_invariant_context,
            at_time=now,
        )
        decision = analysis.decision
        run_id = f"MSEL_{stable_hash({'decision_id': decision.decision_id, 'decision_hash': decision.decision_hash})[:24].upper()}"
        payload = {
            "segment_analysis": analysis.segment_analysis.to_dict(),
            "cut_analysis": analysis.cut_analysis.to_dict(),
            "dominator_analysis": analysis.dominator_analysis.to_dict(),
            "global_assumptions": analysis.global_assumptions.to_dict(),
            "alternative_analysis": analysis.alternative_analysis.to_dict(),
            "hard_invariants": analysis.hard_invariants.to_dict(),
            "impact_features": analysis.impact_features.to_dict(),
            "local_feasibility": analysis.local_feasibility.to_dict(),
            "decision": decision.to_dict(),
        }
        record = ModeSelectionRunRecord(
            mode_selection_run_id=run_id,
            decision_id=decision.decision_id,
            plan_version_id=decision.plan_version_id,
            event_id=decision.event_id,
            propagation_run_id=decision.propagation_run_id,
            graph_fingerprint=decision.graph_fingerprint,
            propagation_hash=decision.propagation_hash,
            selected_mode=decision.selected_mode,
            decision_status=decision.decision_status,
            reason_codes=decision.reason_codes,
            cut_analysis_hash=decision.cut_analysis_hash,
            dominator_analysis_hash=decision.dominator_analysis_hash,
            local_feasibility_hash=decision.local_feasibility_hash,
            decision_hash=decision.decision_hash,
            selector_name=decision.selector_name,
            selector_version=decision.selector_version,
            config_hash=decision.config_hash,
            result_payload=payload,
            created_at=now,
            schema_version=MODE_SELECTION_RUN_SCHEMA_VERSION,
        )
        events = self._events(analysis, plan_version, now)
        if dry_run:
            return ModeSelectionPersistenceResult(
                analysis=analysis,
                run_record=record,
                decision=decision,
                assurance_events=events,
                already_exists=False,
                dry_run=True,
            )
        try:
            with assurance_transaction(self.connection):
                ModeSelectionRunRepository(self.connection).create(record)
                self._checkpoint("run")
                ModeDecisionRepository(self.connection).create(
                    mode_selection_run_id=run_id, decision=decision
                )
                self._checkpoint("decision")
                event_repository = AssuranceEventRepository(self.connection)
                for item in events:
                    event_repository.create(item)
                self._checkpoint("events")
        except Exception as exc:
            raise ModeSelectionPersistenceError(
                "mode-selection transaction failed"
            ) from exc
        return ModeSelectionPersistenceResult(
            analysis=analysis,
            run_record=record,
            decision=decision,
            assurance_events=events,
            already_exists=False,
            dry_run=False,
        )


__all__ = [
    "ModeSelectionPersistenceError",
    "ModeSelectionPersistenceResult",
    "ModeSelectionService",
]
