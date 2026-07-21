"""Idempotent SQLite migrations for the explicit assurance store."""

from __future__ import annotations

import hashlib
import sqlite3
from datetime import datetime, timezone

from fire_agent_demo.runtime.stages.context.state.runtime_state.schema import (
    SCHEMA_STATEMENTS,
)


A_CHAM_SCHEMA_VERSION = "a-cham-runtime-assurance-v1"
A_CHAM_MIGRATION_ID = "001_a_cham_method_enablement"
ACTAH_GRAPH_SCHEMA_VERSION = "a-cham-actah-graph-storage-v1"
ACTAH_GRAPH_MIGRATION_ID = "002_actah_graph_snapshots"
DEPENDENCY_COMPILER_SCHEMA_VERSION = "a-cham-dependency-compiler-storage-v1"
DEPENDENCY_COMPILER_MIGRATION_ID = "003_dependency_compiler_audit"
INVALIDATION_SCHEMA_VERSION = "a-cham-invalidation-storage-v1"
INVALIDATION_MIGRATION_ID = "004_invalidation_runs"
MODE_SELECTION_SCHEMA_VERSION = "a-cham-mode-selection-storage-v1"
MODE_SELECTION_MIGRATION_ID = "005_mode_selection_runs"
MARP_REPAIR_SCHEMA_VERSION = "a-cham-marp-repair-storage-v1"
MARP_REPAIR_MIGRATION_ID = "006_marp_repair_runs"
REVERIFICATION_SCHEMA_VERSION = "a-cham-reverification-storage-v1"
REVERIFICATION_MIGRATION_ID = "007_selective_reverification"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _column_names(connection: sqlite3.Connection, table: str) -> set[str]:
    return {str(row[1]) for row in connection.execute(f"PRAGMA table_info({table})")}


def _add_column_if_missing(
    connection: sqlite3.Connection, table: str, definition: str
) -> None:
    name = definition.split()[0]
    if name not in _column_names(connection, table):
        connection.execute(f"ALTER TABLE {table} ADD COLUMN {definition}")


def _legacy_state_event_compatibility(connection: sqlite3.Connection) -> None:
    columns = {
        "event_key": "event_key TEXT",
        "scene_id": "scene_id TEXT",
        "incident_id": "incident_id TEXT",
        "observed_at": "observed_at TEXT",
        "received_at": "received_at TEXT",
        "confidence": "confidence REAL",
        "source_version": "source_version TEXT",
        "related_snapshot_id": "related_snapshot_id TEXT",
        "schema_version": "schema_version TEXT",
        "updated_at": "updated_at TEXT",
        "provenance_json": "provenance_json TEXT",
        "metadata_json": "metadata_json TEXT",
        "previous_state_json": "previous_state_json TEXT",
        "new_state_json": "new_state_json TEXT",
    }
    for definition in columns.values():
        _add_column_if_missing(connection, "state_events", definition)
    connection.execute(
        "UPDATE state_events SET event_key = COALESCE(event_key, 'LEGACY_STATE_EVENT_' || event_id)"
    )
    connection.execute(
        "UPDATE state_events SET scene_id = COALESCE(scene_id, 'LEGACY')"
    )
    connection.execute(
        "UPDATE state_events SET incident_id = COALESCE(incident_id, 'LEGACY')"
    )
    connection.execute(
        "UPDATE state_events SET observed_at = COALESCE(observed_at, created_at)"
    )
    connection.execute(
        "UPDATE state_events SET received_at = COALESCE(received_at, created_at)"
    )
    connection.execute("UPDATE state_events SET confidence = COALESCE(confidence, 0.0)")
    connection.execute(
        "UPDATE state_events SET source_version = COALESCE(source_version, 'legacy')"
    )
    connection.execute(
        "UPDATE state_events SET schema_version = COALESCE(schema_version, 'a-cham-state-event-v1')"
    )
    connection.execute(
        "UPDATE state_events SET updated_at = COALESCE(updated_at, created_at)"
    )
    connection.execute(
        "UPDATE state_events SET provenance_json = COALESCE(provenance_json, '{}')"
    )
    connection.execute(
        "UPDATE state_events SET metadata_json = COALESCE(metadata_json, '{}')"
    )
    connection.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS uq_state_events_event_key ON state_events(event_key)"
    )


def _create_tables(connection: sqlite3.Connection) -> None:
    statements = (
        """
        CREATE TABLE IF NOT EXISTS a_cham_schema_migrations (
            migration_id TEXT PRIMARY KEY,
            schema_version TEXT NOT NULL,
            applied_at TEXT NOT NULL,
            checksum TEXT NOT NULL
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS state_snapshots (
            snapshot_id TEXT PRIMARY KEY,
            scene_id TEXT NOT NULL,
            incident_id TEXT NOT NULL,
            snapshot_version INTEGER NOT NULL CHECK(snapshot_version > 0),
            captured_at TEXT NOT NULL,
            source_event_ids_json TEXT NOT NULL,
            entity_states_json TEXT NOT NULL,
            source_versions_json TEXT NOT NULL,
            completeness_status TEXT NOT NULL,
            confidence_summary_json TEXT NOT NULL,
            conflict_summary_json TEXT NOT NULL,
            freshness_summary_json TEXT NOT NULL,
            snapshot_hash TEXT NOT NULL,
            schema_version TEXT NOT NULL,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            source TEXT NOT NULL,
            provenance_json TEXT NOT NULL,
            metadata_json TEXT NOT NULL,
            UNIQUE(scene_id, incident_id, snapshot_version)
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS state_deltas (
            delta_id TEXT PRIMARY KEY,
            scene_id TEXT NOT NULL,
            incident_id TEXT NOT NULL,
            from_snapshot_id TEXT NOT NULL REFERENCES state_snapshots(snapshot_id),
            to_snapshot_id TEXT NOT NULL REFERENCES state_snapshots(snapshot_id),
            changed_entities_json TEXT NOT NULL,
            added_entities_json TEXT NOT NULL,
            removed_entities_json TEXT NOT NULL,
            changed_fields_json TEXT NOT NULL,
            trigger_event_ids_json TEXT NOT NULL,
            detected_at TEXT NOT NULL,
            delta_hash TEXT NOT NULL,
            schema_version TEXT NOT NULL,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            source TEXT NOT NULL,
            provenance_json TEXT NOT NULL,
            metadata_json TEXT NOT NULL,
            UNIQUE(from_snapshot_id, to_snapshot_id)
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS plan_versions (
            plan_version_id TEXT PRIMARY KEY,
            plan_id TEXT NOT NULL,
            version_number INTEGER NOT NULL CHECK(version_number > 0),
            parent_plan_version_id TEXT REFERENCES plan_versions(plan_version_id),
            scene_id TEXT NOT NULL,
            incident_id TEXT NOT NULL,
            based_on_snapshot_id TEXT REFERENCES state_snapshots(snapshot_id),
            trigger_event_ids_json TEXT NOT NULL,
            planning_mode TEXT NOT NULL,
            plan_steps_json TEXT NOT NULL,
            completed_step_ids_json TEXT NOT NULL,
            candidate_source TEXT NOT NULL,
            agent_brain_trace_id TEXT,
            escp_result_id TEXT,
            verification_status TEXT NOT NULL,
            release_status TEXT NOT NULL,
            plan_hash TEXT NOT NULL,
            real_world_execution_allowed INTEGER NOT NULL DEFAULT 0 CHECK(real_world_execution_allowed = 0),
            schema_version TEXT NOT NULL,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            source TEXT NOT NULL,
            provenance_json TEXT NOT NULL,
            metadata_json TEXT NOT NULL,
            UNIQUE(plan_id, version_number)
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS plan_dependencies (
            dependency_id TEXT PRIMARY KEY,
            plan_id TEXT NOT NULL,
            plan_version_id TEXT NOT NULL REFERENCES plan_versions(plan_version_id),
            plan_step_id TEXT NOT NULL,
            action_id TEXT NOT NULL,
            dependency_type TEXT NOT NULL,
            dependency_source_id TEXT NOT NULL,
            relation_type TEXT NOT NULL,
            logical_group_id TEXT,
            logical_operator TEXT NOT NULL,
            is_hard INTEGER NOT NULL CHECK(is_hard IN (0,1)),
            criticality TEXT NOT NULL,
            confidence REAL NOT NULL CHECK(confidence >= 0 AND confidence <= 1),
            authority_level TEXT NOT NULL,
            valid_from TEXT,
            valid_until TEXT,
            source_version TEXT,
            snapshot_id TEXT REFERENCES state_snapshots(snapshot_id),
            invalidating_event_types_json TEXT NOT NULL,
            propagation_policy TEXT NOT NULL,
            extraction_method TEXT NOT NULL,
            validation_status TEXT NOT NULL,
            review_status TEXT NOT NULL,
            current_status TEXT NOT NULL,
            invalidation_reason TEXT,
            schema_version TEXT NOT NULL,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            source TEXT NOT NULL,
            provenance_json TEXT NOT NULL,
            metadata_json TEXT NOT NULL,
            UNIQUE(plan_version_id, plan_step_id, dependency_type, dependency_source_id, relation_type)
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS assurance_certificates (
            certificate_id TEXT PRIMARY KEY,
            certificate_type TEXT NOT NULL,
            plan_id TEXT NOT NULL,
            plan_version_id TEXT NOT NULL REFERENCES plan_versions(plan_version_id),
            action_id TEXT,
            plan_step_id TEXT,
            verification_status TEXT NOT NULL,
            release_eligibility TEXT NOT NULL,
            issued_by TEXT NOT NULL,
            verifier_name TEXT NOT NULL,
            verifier_version TEXT NOT NULL,
            policy_bundle_version TEXT NOT NULL,
            resource_bundle_hash TEXT NOT NULL,
            snapshot_id TEXT REFERENCES state_snapshots(snapshot_id),
            dependency_hash TEXT NOT NULL,
            proof_payload_json TEXT NOT NULL,
            failure_reasons_json TEXT NOT NULL,
            valid_from TEXT NOT NULL,
            valid_until TEXT,
            revoked_at TEXT,
            revocation_reason TEXT,
            certificate_hash TEXT NOT NULL,
            real_world_execution_allowed INTEGER NOT NULL DEFAULT 0 CHECK(real_world_execution_allowed = 0),
            schema_version TEXT NOT NULL,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            source TEXT NOT NULL,
            provenance_json TEXT NOT NULL,
            metadata_json TEXT NOT NULL
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS certificate_dependencies (
            certificate_dependency_id TEXT PRIMARY KEY,
            certificate_id TEXT NOT NULL REFERENCES assurance_certificates(certificate_id),
            dependency_id TEXT NOT NULL REFERENCES plan_dependencies(dependency_id),
            dependency_hash TEXT NOT NULL,
            dependency_status_at_issue TEXT NOT NULL,
            source_version_at_issue TEXT,
            snapshot_id_at_issue TEXT,
            is_critical INTEGER NOT NULL CHECK(is_critical IN (0,1)),
            schema_version TEXT NOT NULL,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            source TEXT NOT NULL,
            provenance_json TEXT NOT NULL,
            metadata_json TEXT NOT NULL,
            UNIQUE(certificate_id, dependency_id)
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS verification_cache_entries (
            cache_entry_id TEXT PRIMARY KEY,
            certificate_id TEXT REFERENCES assurance_certificates(certificate_id),
            plan_version_id TEXT NOT NULL REFERENCES plan_versions(plan_version_id),
            action_id TEXT,
            dependency_hash TEXT NOT NULL,
            verifier_name TEXT NOT NULL,
            verifier_version TEXT NOT NULL,
            policy_bundle_version TEXT NOT NULL,
            resource_bundle_hash TEXT NOT NULL,
            verification_result_json TEXT NOT NULL,
            valid_until TEXT,
            cache_status TEXT NOT NULL,
            schema_version TEXT NOT NULL,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            source TEXT NOT NULL,
            provenance_json TEXT NOT NULL,
            metadata_json TEXT NOT NULL,
            UNIQUE(plan_version_id, action_id, dependency_hash, verifier_name, verifier_version, policy_bundle_version, resource_bundle_hash)
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS assurance_events (
            assurance_event_id TEXT PRIMARY KEY,
            scene_id TEXT,
            incident_id TEXT,
            plan_id TEXT,
            plan_version_id TEXT REFERENCES plan_versions(plan_version_id),
            certificate_id TEXT REFERENCES assurance_certificates(certificate_id),
            dependency_id TEXT REFERENCES plan_dependencies(dependency_id),
            event_type TEXT NOT NULL,
            event_payload_json TEXT NOT NULL,
            triggered_by TEXT NOT NULL,
            occurred_at TEXT NOT NULL,
            schema_version TEXT NOT NULL,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            source TEXT NOT NULL,
            provenance_json TEXT NOT NULL,
            metadata_json TEXT NOT NULL
        )
        """,
    )
    for statement in statements:
        connection.execute(statement)

    indexes = (
        "CREATE INDEX IF NOT EXISTS idx_snapshots_scene_incident_captured ON state_snapshots(scene_id, incident_id, captured_at)",
        "CREATE INDEX IF NOT EXISTS idx_deltas_snapshots ON state_deltas(from_snapshot_id, to_snapshot_id)",
        "CREATE INDEX IF NOT EXISTS idx_plan_versions_scene_incident ON plan_versions(scene_id, incident_id)",
        "CREATE INDEX IF NOT EXISTS idx_dependencies_plan_version ON plan_dependencies(plan_version_id)",
        "CREATE INDEX IF NOT EXISTS idx_dependencies_action ON plan_dependencies(action_id)",
        "CREATE INDEX IF NOT EXISTS idx_dependencies_source ON plan_dependencies(dependency_source_id)",
        "CREATE INDEX IF NOT EXISTS idx_dependencies_status ON plan_dependencies(current_status)",
        "CREATE INDEX IF NOT EXISTS idx_certificates_plan_version ON assurance_certificates(plan_version_id)",
        "CREATE INDEX IF NOT EXISTS idx_certificates_action ON assurance_certificates(action_id)",
        "CREATE INDEX IF NOT EXISTS idx_certificate_dependencies_certificate ON certificate_dependencies(certificate_id)",
        "CREATE INDEX IF NOT EXISTS idx_certificate_dependencies_dependency ON certificate_dependencies(dependency_id)",
        "CREATE INDEX IF NOT EXISTS idx_cache_dependency_hash ON verification_cache_entries(dependency_hash)",
        "CREATE INDEX IF NOT EXISTS idx_cache_verifier_policy ON verification_cache_entries(verifier_version, policy_bundle_version)",
        "CREATE INDEX IF NOT EXISTS idx_assurance_events_plan_version_type ON assurance_events(plan_version_id, event_type)",
    )
    for statement in indexes:
        connection.execute(statement)


def _create_immutability_triggers(connection: sqlite3.Connection) -> None:
    immutable_tables = (
        "state_snapshots",
        "state_deltas",
        "plan_versions",
        "plan_dependencies",
        "certificate_dependencies",
        "assurance_events",
    )
    for table in immutable_tables:
        connection.execute(
            f"CREATE TRIGGER IF NOT EXISTS prevent_{table}_update BEFORE UPDATE ON {table} BEGIN SELECT RAISE(ABORT, '{table} records are immutable'); END"
        )
        connection.execute(
            f"CREATE TRIGGER IF NOT EXISTS prevent_{table}_delete BEFORE DELETE ON {table} BEGIN SELECT RAISE(ABORT, '{table} records are immutable'); END"
        )
    connection.execute(
        """
        CREATE TRIGGER IF NOT EXISTS allow_certificate_revocation_only
        BEFORE UPDATE ON assurance_certificates
        WHEN NOT (
            OLD.revoked_at IS NULL AND NEW.revoked_at IS NOT NULL
            AND NEW.verification_status = 'REVOKED'
            AND NEW.revocation_reason IS NOT NULL
            AND OLD.certificate_id = NEW.certificate_id
            AND OLD.certificate_hash = NEW.certificate_hash
            AND OLD.plan_version_id = NEW.plan_version_id
            AND OLD.certificate_type IS NEW.certificate_type
            AND OLD.plan_id IS NEW.plan_id
            AND OLD.action_id IS NEW.action_id
            AND OLD.plan_step_id IS NEW.plan_step_id
            AND OLD.issued_by IS NEW.issued_by
            AND OLD.verifier_name IS NEW.verifier_name
            AND OLD.verifier_version IS NEW.verifier_version
            AND OLD.policy_bundle_version IS NEW.policy_bundle_version
            AND OLD.resource_bundle_hash IS NEW.resource_bundle_hash
            AND OLD.snapshot_id IS NEW.snapshot_id
            AND OLD.dependency_hash IS NEW.dependency_hash
            AND OLD.proof_payload_json IS NEW.proof_payload_json
            AND OLD.failure_reasons_json IS NEW.failure_reasons_json
            AND OLD.valid_from IS NEW.valid_from
            AND OLD.valid_until IS NEW.valid_until
            AND OLD.real_world_execution_allowed IS NEW.real_world_execution_allowed
            AND OLD.schema_version IS NEW.schema_version
            AND OLD.created_at IS NEW.created_at
            AND OLD.source IS NEW.source
            AND OLD.provenance_json IS NEW.provenance_json
            AND OLD.metadata_json IS NEW.metadata_json
        )
        BEGIN SELECT RAISE(ABORT, 'assurance certificates are immutable except revocation'); END
        """
    )


def _create_actah_graph_snapshots(connection: sqlite3.Connection) -> None:
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS actah_graph_snapshots (
            graph_id TEXT PRIMARY KEY,
            scene_id TEXT NOT NULL,
            incident_id TEXT NOT NULL,
            plan_id TEXT NOT NULL,
            plan_version_id TEXT NOT NULL REFERENCES plan_versions(plan_version_id),
            snapshot_id TEXT REFERENCES state_snapshots(snapshot_id),
            graph_version TEXT NOT NULL,
            schema_version TEXT NOT NULL,
            fingerprint TEXT NOT NULL UNIQUE,
            source_bundle_hash TEXT NOT NULL,
            completeness_status TEXT NOT NULL,
            payload_json TEXT NOT NULL,
            created_at TEXT NOT NULL,
            UNIQUE(plan_version_id, graph_version, source_bundle_hash)
        )
        """
    )
    connection.execute(
        "CREATE INDEX IF NOT EXISTS idx_actah_graph_scene_incident ON actah_graph_snapshots(scene_id, incident_id, created_at)"
    )
    connection.execute(
        "CREATE INDEX IF NOT EXISTS idx_actah_graph_plan_version ON actah_graph_snapshots(plan_version_id)"
    )
    connection.execute(
        "CREATE INDEX IF NOT EXISTS idx_actah_graph_snapshot ON actah_graph_snapshots(snapshot_id)"
    )
    connection.execute(
        "CREATE TRIGGER IF NOT EXISTS prevent_actah_graph_snapshots_update BEFORE UPDATE ON actah_graph_snapshots BEGIN SELECT RAISE(ABORT, 'actah graph snapshots are immutable'); END"
    )
    connection.execute(
        "CREATE TRIGGER IF NOT EXISTS prevent_actah_graph_snapshots_delete BEFORE DELETE ON actah_graph_snapshots BEGIN SELECT RAISE(ABORT, 'actah graph snapshots are immutable'); END"
    )


def _create_dependency_compilation_tables(connection: sqlite3.Connection) -> None:
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS dependency_compilation_runs (
            compilation_id TEXT PRIMARY KEY,
            plan_version_id TEXT NOT NULL REFERENCES plan_versions(plan_version_id),
            snapshot_id TEXT REFERENCES state_snapshots(snapshot_id),
            compiler_name TEXT NOT NULL,
            compiler_version TEXT NOT NULL,
            config_hash TEXT NOT NULL,
            source_bundle_hash TEXT NOT NULL,
            compilation_hash TEXT NOT NULL UNIQUE,
            completeness_status TEXT NOT NULL,
            completeness_report_json TEXT NOT NULL,
            audit_manifest_json TEXT NOT NULL,
            created_at TEXT NOT NULL,
            schema_version TEXT NOT NULL,
            UNIQUE(plan_version_id, compiler_version, config_hash, source_bundle_hash)
        )
        """
    )
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS dependency_candidates (
            compilation_id TEXT NOT NULL REFERENCES dependency_compilation_runs(compilation_id),
            candidate_id TEXT NOT NULL,
            plan_version_id TEXT NOT NULL REFERENCES plan_versions(plan_version_id),
            candidate_status TEXT NOT NULL,
            dependency_type TEXT NOT NULL,
            relation_type TEXT NOT NULL,
            is_critical INTEGER NOT NULL CHECK(is_critical IN (0,1)),
            payload_json TEXT NOT NULL,
            PRIMARY KEY(compilation_id, candidate_id)
        )
        """
    )
    for statement in (
        "CREATE INDEX IF NOT EXISTS idx_dependency_runs_plan_version ON dependency_compilation_runs(plan_version_id, created_at)",
        "CREATE INDEX IF NOT EXISTS idx_dependency_runs_status ON dependency_compilation_runs(completeness_status)",
        "CREATE INDEX IF NOT EXISTS idx_dependency_candidates_status ON dependency_candidates(compilation_id, candidate_status)",
        "CREATE INDEX IF NOT EXISTS idx_dependency_candidates_type ON dependency_candidates(plan_version_id, dependency_type)",
    ):
        connection.execute(statement)
    for table in ("dependency_compilation_runs", "dependency_candidates"):
        connection.execute(
            f"CREATE TRIGGER IF NOT EXISTS prevent_{table}_update BEFORE UPDATE ON {table} BEGIN SELECT RAISE(ABORT, '{table} records are immutable'); END"
        )
        connection.execute(
            f"CREATE TRIGGER IF NOT EXISTS prevent_{table}_delete BEFORE DELETE ON {table} BEGIN SELECT RAISE(ABORT, '{table} records are immutable'); END"
        )


def _create_invalidation_tables(connection: sqlite3.Connection) -> None:
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS invalidation_runs (
            propagation_run_id TEXT PRIMARY KEY,
            event_id TEXT NOT NULL,
            event_type TEXT NOT NULL,
            subject_type TEXT NOT NULL,
            subject_id TEXT NOT NULL,
            plan_version_id TEXT NOT NULL REFERENCES plan_versions(plan_version_id),
            graph_id_before TEXT NOT NULL REFERENCES actah_graph_snapshots(graph_id),
            graph_id_after TEXT NOT NULL REFERENCES actah_graph_snapshots(graph_id),
            graph_fingerprint_before TEXT NOT NULL,
            graph_fingerprint_after TEXT NOT NULL,
            dependency_compilation_hash TEXT NOT NULL,
            engine_name TEXT NOT NULL,
            engine_version TEXT NOT NULL,
            config_hash TEXT NOT NULL,
            event_payload_json TEXT NOT NULL,
            result_payload_json TEXT NOT NULL,
            release_before INTEGER NOT NULL CHECK(release_before IN (0,1)),
            release_after INTEGER NOT NULL CHECK(release_after IN (0,1)),
            propagation_hash TEXT NOT NULL UNIQUE,
            status TEXT NOT NULL,
            created_at TEXT NOT NULL,
            schema_version TEXT NOT NULL,
            UNIQUE(event_id, plan_version_id, graph_fingerprint_before, engine_version, config_hash)
        )
        """
    )
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS invalidation_object_changes (
            change_id TEXT PRIMARY KEY,
            propagation_run_id TEXT NOT NULL REFERENCES invalidation_runs(propagation_run_id),
            object_id TEXT NOT NULL,
            object_type TEXT NOT NULL,
            previous_status TEXT NOT NULL,
            new_status TEXT NOT NULL,
            reason_code TEXT NOT NULL,
            parent_cause_ids_json TEXT NOT NULL,
            payload_json TEXT NOT NULL,
            created_at TEXT NOT NULL,
            schema_version TEXT NOT NULL,
            UNIQUE(propagation_run_id, object_id, new_status, reason_code)
        )
        """
    )
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS certificate_revocations (
            revocation_id TEXT PRIMARY KEY,
            propagation_run_id TEXT NOT NULL REFERENCES invalidation_runs(propagation_run_id),
            certificate_id TEXT NOT NULL REFERENCES assurance_certificates(certificate_id),
            event_id TEXT NOT NULL,
            reason_codes_json TEXT NOT NULL,
            revoked_at TEXT NOT NULL,
            previous_release_eligibility TEXT NOT NULL,
            schema_version TEXT NOT NULL,
            UNIQUE(certificate_id, event_id)
        )
        """
    )
    for statement in (
        "CREATE INDEX IF NOT EXISTS idx_invalidation_runs_plan ON invalidation_runs(plan_version_id, created_at)",
        "CREATE INDEX IF NOT EXISTS idx_invalidation_runs_event ON invalidation_runs(event_id)",
        "CREATE INDEX IF NOT EXISTS idx_invalidation_changes_run ON invalidation_object_changes(propagation_run_id, object_type)",
        "CREATE INDEX IF NOT EXISTS idx_revocations_run ON certificate_revocations(propagation_run_id)",
        "CREATE INDEX IF NOT EXISTS idx_revocations_certificate ON certificate_revocations(certificate_id)",
    ):
        connection.execute(statement)
    for table in (
        "invalidation_runs",
        "invalidation_object_changes",
        "certificate_revocations",
    ):
        connection.execute(
            f"CREATE TRIGGER IF NOT EXISTS prevent_{table}_update BEFORE UPDATE ON {table} BEGIN SELECT RAISE(ABORT, '{table} records are immutable'); END"
        )
        connection.execute(
            f"CREATE TRIGGER IF NOT EXISTS prevent_{table}_delete BEFORE DELETE ON {table} BEGIN SELECT RAISE(ABORT, '{table} records are immutable'); END"
        )


def _create_mode_selection_tables(connection: sqlite3.Connection) -> None:
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS mode_selection_runs (
            mode_selection_run_id TEXT PRIMARY KEY,
            decision_id TEXT NOT NULL UNIQUE,
            plan_version_id TEXT NOT NULL REFERENCES plan_versions(plan_version_id),
            event_id TEXT NOT NULL,
            propagation_run_id TEXT NOT NULL REFERENCES invalidation_runs(propagation_run_id),
            graph_fingerprint TEXT NOT NULL,
            propagation_hash TEXT NOT NULL,
            selected_mode TEXT NOT NULL CHECK(selected_mode IN ('NO_OP','LOCAL_REPAIR','GLOBAL_REPLAN','IMMEDIATE_SAFE_BLOCK')),
            decision_status TEXT NOT NULL CHECK(decision_status IN ('DECIDED','FAIL_CLOSED','INVALID_INPUT','INCOMPLETE_ANALYSIS')),
            reason_codes_json TEXT NOT NULL,
            cut_analysis_hash TEXT NOT NULL,
            dominator_analysis_hash TEXT NOT NULL,
            local_feasibility_hash TEXT NOT NULL,
            decision_hash TEXT NOT NULL UNIQUE,
            selector_name TEXT NOT NULL,
            selector_version TEXT NOT NULL,
            config_hash TEXT NOT NULL,
            result_payload_json TEXT NOT NULL,
            created_at TEXT NOT NULL,
            schema_version TEXT NOT NULL,
            UNIQUE(propagation_run_id, graph_fingerprint, selector_version, config_hash)
        )
        """
    )
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS mode_decisions (
            decision_id TEXT PRIMARY KEY,
            mode_selection_run_id TEXT NOT NULL UNIQUE REFERENCES mode_selection_runs(mode_selection_run_id),
            plan_version_id TEXT NOT NULL REFERENCES plan_versions(plan_version_id),
            event_id TEXT NOT NULL,
            propagation_run_id TEXT NOT NULL REFERENCES invalidation_runs(propagation_run_id),
            selected_mode TEXT NOT NULL CHECK(selected_mode IN ('NO_OP','LOCAL_REPAIR','GLOBAL_REPLAN','IMMEDIATE_SAFE_BLOCK')),
            decision_status TEXT NOT NULL CHECK(decision_status IN ('DECIDED','FAIL_CLOSED','INVALID_INPUT','INCOMPLETE_ANALYSIS')),
            reason_codes_json TEXT NOT NULL,
            decision_trace_json TEXT NOT NULL,
            decision_payload_json TEXT NOT NULL,
            decision_hash TEXT NOT NULL UNIQUE,
            created_at TEXT NOT NULL,
            schema_version TEXT NOT NULL
        )
        """
    )
    for statement in (
        "CREATE INDEX IF NOT EXISTS idx_mode_runs_plan ON mode_selection_runs(plan_version_id, created_at)",
        "CREATE INDEX IF NOT EXISTS idx_mode_runs_event ON mode_selection_runs(event_id)",
        "CREATE INDEX IF NOT EXISTS idx_mode_runs_selected ON mode_selection_runs(selected_mode, decision_status)",
        "CREATE INDEX IF NOT EXISTS idx_mode_decisions_plan ON mode_decisions(plan_version_id, created_at)",
    ):
        connection.execute(statement)
    for table in ("mode_selection_runs", "mode_decisions"):
        connection.execute(
            f"CREATE TRIGGER IF NOT EXISTS prevent_{table}_update BEFORE UPDATE ON {table} BEGIN SELECT RAISE(ABORT, '{table} records are immutable'); END"
        )
        connection.execute(
            f"CREATE TRIGGER IF NOT EXISTS prevent_{table}_delete BEFORE DELETE ON {table} BEGIN SELECT RAISE(ABORT, '{table} records are immutable'); END"
        )


def _create_marp_repair_tables(connection: sqlite3.Connection) -> None:
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS marp_problems (
            problem_id TEXT PRIMARY KEY,
            original_plan_version_id TEXT NOT NULL REFERENCES plan_versions(plan_version_id),
            mode_decision_id TEXT NOT NULL,
            mode TEXT NOT NULL CHECK(mode IN ('NO_OP','LOCAL_REPAIR','GLOBAL_REPLAN','IMMEDIATE_SAFE_BLOCK')),
            problem_hash TEXT NOT NULL UNIQUE,
            cost_config_hash TEXT NOT NULL,
            completeness_status TEXT NOT NULL,
            payload_json TEXT NOT NULL,
            created_at TEXT NOT NULL,
            schema_version TEXT NOT NULL
        )
        """
    )
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS repair_runs (
            repair_run_id TEXT PRIMARY KEY,
            problem_id TEXT NOT NULL REFERENCES marp_problems(problem_id),
            mode_decision_id TEXT NOT NULL,
            original_plan_version_id TEXT NOT NULL REFERENCES plan_versions(plan_version_id),
            new_plan_version_id TEXT REFERENCES plan_versions(plan_version_id),
            solver_type TEXT NOT NULL,
            solver_version TEXT NOT NULL,
            config_hash TEXT NOT NULL,
            problem_hash TEXT NOT NULL,
            solution_hash TEXT NOT NULL,
            status TEXT NOT NULL,
            objective_breakdown_json TEXT NOT NULL,
            hard_constraint_status TEXT NOT NULL,
            candidate_count INTEGER NOT NULL CHECK(candidate_count >= 0),
            verification_status TEXT NOT NULL,
            safety_status TEXT NOT NULL,
            hitl_status TEXT NOT NULL,
            final_gate_status TEXT NOT NULL,
            fallback_used INTEGER NOT NULL CHECK(fallback_used IN (0,1)),
            result_payload_json TEXT NOT NULL,
            created_at TEXT NOT NULL,
            schema_version TEXT NOT NULL,
            UNIQUE(problem_id, solver_type, solver_version, config_hash)
        )
        """
    )
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS repair_candidates (
            candidate_id TEXT PRIMARY KEY,
            repair_run_id TEXT NOT NULL REFERENCES repair_runs(repair_run_id),
            source TEXT NOT NULL,
            status TEXT NOT NULL,
            objective_breakdown_json TEXT NOT NULL,
            candidate_plan_json TEXT NOT NULL,
            candidate_hash TEXT NOT NULL,
            created_at TEXT NOT NULL,
            UNIQUE(repair_run_id, candidate_hash)
        )
        """
    )
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS repair_solutions (
            solution_id TEXT PRIMARY KEY,
            repair_run_id TEXT NOT NULL REFERENCES repair_runs(repair_run_id),
            problem_id TEXT NOT NULL REFERENCES marp_problems(problem_id),
            solver_type TEXT NOT NULL,
            status TEXT NOT NULL,
            objective_value INTEGER,
            solution_hash TEXT NOT NULL UNIQUE,
            solution_payload_json TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
        """
    )
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS repair_verification_results (
            verification_id TEXT PRIMARY KEY,
            repair_run_id TEXT NOT NULL REFERENCES repair_runs(repair_run_id),
            candidate_id TEXT NOT NULL,
            escp_status TEXT NOT NULL,
            safety_status TEXT NOT NULL,
            hitl_status TEXT NOT NULL,
            final_gate_status TEXT NOT NULL,
            accepted INTEGER NOT NULL CHECK(accepted IN (0,1)),
            verification_hash TEXT NOT NULL UNIQUE,
            result_payload_json TEXT NOT NULL,
            created_at TEXT NOT NULL,
            UNIQUE(repair_run_id, candidate_id)
        )
        """
    )
    for statement in (
        "CREATE INDEX IF NOT EXISTS idx_marp_problems_plan ON marp_problems(original_plan_version_id, created_at)",
        "CREATE INDEX IF NOT EXISTS idx_repair_runs_plan ON repair_runs(original_plan_version_id, created_at)",
        "CREATE INDEX IF NOT EXISTS idx_repair_runs_status ON repair_runs(status, created_at)",
        "CREATE INDEX IF NOT EXISTS idx_repair_candidates_run ON repair_candidates(repair_run_id, status)",
        "CREATE INDEX IF NOT EXISTS idx_repair_solutions_run ON repair_solutions(repair_run_id, solver_type)",
        "CREATE INDEX IF NOT EXISTS idx_repair_verification_run ON repair_verification_results(repair_run_id, accepted)",
    ):
        connection.execute(statement)
    for table in (
        "marp_problems",
        "repair_runs",
        "repair_candidates",
        "repair_solutions",
        "repair_verification_results",
    ):
        connection.execute(
            f"CREATE TRIGGER IF NOT EXISTS prevent_{table}_update BEFORE UPDATE ON {table} BEGIN SELECT RAISE(ABORT, '{table} records are immutable'); END"
        )
        connection.execute(
            f"CREATE TRIGGER IF NOT EXISTS prevent_{table}_delete BEFORE DELETE ON {table} BEGIN SELECT RAISE(ABORT, '{table} records are immutable'); END"
        )


def _create_reverification_tables(connection: sqlite3.Connection) -> None:
    cache_columns = (
        "verification_target_type TEXT",
        "semantic_fingerprint TEXT",
        "dependency_closure_hash TEXT",
        "snapshot_compatibility_hash TEXT",
        "action_catalog_version TEXT",
        "confirmation_context_hash TEXT",
        "plan_ordering_context_hash TEXT",
        "semantic_cache_key TEXT",
        "cache_entry_version TEXT",
        "source_certificate_hash TEXT",
        "invalidation_reason TEXT",
        "invalidated_at TEXT",
    )
    for definition in cache_columns:
        _add_column_if_missing(connection, "verification_cache_entries", definition)
    connection.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS uq_cache_semantic_key ON verification_cache_entries(semantic_cache_key) WHERE semantic_cache_key IS NOT NULL"
    )
    connection.execute(
        "CREATE INDEX IF NOT EXISTS idx_cache_closure_context ON verification_cache_entries(dependency_closure_hash, verifier_version, policy_bundle_version, resource_bundle_hash)"
    )
    statements = (
        """
        CREATE TABLE IF NOT EXISTS semantic_diffs (
            diff_id TEXT PRIMARY KEY,
            old_plan_version_id TEXT NOT NULL REFERENCES plan_versions(plan_version_id),
            new_plan_version_id TEXT NOT NULL REFERENCES plan_versions(plan_version_id),
            old_graph_fingerprint TEXT NOT NULL,
            new_graph_fingerprint TEXT NOT NULL,
            semantic_diff_hash TEXT NOT NULL UNIQUE,
            diff_complete INTEGER NOT NULL CHECK(diff_complete IN (0,1)),
            payload_json TEXT NOT NULL,
            created_at TEXT NOT NULL,
            schema_version TEXT NOT NULL
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS reverification_scopes (
            scope_id TEXT PRIMARY KEY,
            diff_id TEXT NOT NULL REFERENCES semantic_diffs(diff_id),
            old_plan_version_id TEXT NOT NULL REFERENCES plan_versions(plan_version_id),
            new_plan_version_id TEXT NOT NULL REFERENCES plan_versions(plan_version_id),
            scope_hash TEXT NOT NULL UNIQUE,
            scope_complete INTEGER NOT NULL CHECK(scope_complete IN (0,1)),
            full_fallback_required INTEGER NOT NULL CHECK(full_fallback_required IN (0,1)),
            payload_json TEXT NOT NULL,
            created_at TEXT NOT NULL,
            schema_version TEXT NOT NULL
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS reverification_runs (
            run_id TEXT PRIMARY KEY,
            old_plan_version_id TEXT NOT NULL REFERENCES plan_versions(plan_version_id),
            new_plan_version_id TEXT NOT NULL REFERENCES plan_versions(plan_version_id),
            diff_id TEXT NOT NULL REFERENCES semantic_diffs(diff_id),
            scope_id TEXT NOT NULL REFERENCES reverification_scopes(scope_id),
            semantic_diff_hash TEXT NOT NULL,
            scope_hash TEXT NOT NULL,
            graph_fingerprint_old TEXT NOT NULL,
            graph_fingerprint_new TEXT NOT NULL,
            dependency_hash_old TEXT NOT NULL,
            dependency_hash_new TEXT NOT NULL,
            cache_hits INTEGER NOT NULL CHECK(cache_hits >= 0),
            cache_misses INTEGER NOT NULL CHECK(cache_misses >= 0),
            cache_rejections INTEGER NOT NULL CHECK(cache_rejections >= 0),
            preserved_certificate_ids_json TEXT NOT NULL,
            source_certificate_ids_json TEXT NOT NULL,
            new_certificate_ids_json TEXT NOT NULL,
            reverified_object_ids_json TEXT NOT NULL,
            full_fallback_used INTEGER NOT NULL CHECK(full_fallback_used IN (0,1)),
            incremental_verdict TEXT NOT NULL,
            full_verdict TEXT NOT NULL,
            equivalent INTEGER NOT NULL CHECK(equivalent IN (0,1)),
            unsafe_acceptance INTEGER NOT NULL CHECK(unsafe_acceptance IN (0,1)),
            selector_version TEXT NOT NULL,
            executor_version TEXT NOT NULL,
            reuse_policy_version TEXT NOT NULL,
            config_hash TEXT NOT NULL,
            result_payload_json TEXT NOT NULL,
            created_at TEXT NOT NULL,
            schema_version TEXT NOT NULL,
            UNIQUE(old_plan_version_id,new_plan_version_id,semantic_diff_hash,scope_hash,executor_version,reuse_policy_version,config_hash)
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS certificate_reuse_decisions (
            decision_id TEXT PRIMARY KEY,
            run_id TEXT NOT NULL REFERENCES reverification_runs(run_id),
            source_certificate_id TEXT NOT NULL REFERENCES assurance_certificates(certificate_id),
            source_plan_version_id TEXT NOT NULL REFERENCES plan_versions(plan_version_id),
            target_plan_version_id TEXT NOT NULL REFERENCES plan_versions(plan_version_id),
            target_action_id TEXT,
            decision TEXT NOT NULL,
            reuse_type TEXT NOT NULL,
            decision_hash TEXT NOT NULL UNIQUE,
            payload_json TEXT NOT NULL,
            created_at TEXT NOT NULL,
            schema_version TEXT NOT NULL
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS verification_cache_decisions (
            cache_decision_id TEXT PRIMARY KEY,
            run_id TEXT NOT NULL REFERENCES reverification_runs(run_id),
            cache_entry_id TEXT REFERENCES verification_cache_entries(cache_entry_id),
            cache_key_hash TEXT NOT NULL,
            raw_cache_hit INTEGER NOT NULL CHECK(raw_cache_hit IN (0,1)),
            accepted_cache_hit INTEGER NOT NULL CHECK(accepted_cache_hit IN (0,1)),
            rejected_cache_hit INTEGER NOT NULL CHECK(rejected_cache_hit IN (0,1)),
            cache_miss INTEGER NOT NULL CHECK(cache_miss IN (0,1)),
            state TEXT NOT NULL,
            rejection_reason TEXT,
            payload_json TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS incremental_verification_results (
            run_id TEXT PRIMARY KEY REFERENCES reverification_runs(run_id),
            result_hash TEXT NOT NULL UNIQUE,
            verdict TEXT NOT NULL,
            release_eligibility INTEGER NOT NULL CHECK(release_eligibility IN (0,1)),
            payload_json TEXT NOT NULL,
            created_at TEXT NOT NULL,
            schema_version TEXT NOT NULL
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS equivalence_results (
            equivalence_hash TEXT PRIMARY KEY,
            run_id TEXT NOT NULL UNIQUE REFERENCES reverification_runs(run_id),
            incremental_result_hash TEXT NOT NULL,
            full_result_hash TEXT NOT NULL,
            equivalent INTEGER NOT NULL CHECK(equivalent IN (0,1)),
            critical_verdict_equivalent INTEGER NOT NULL CHECK(critical_verdict_equivalent IN (0,1)),
            unsafe_incremental_acceptance INTEGER NOT NULL CHECK(unsafe_incremental_acceptance IN (0,1)),
            payload_json TEXT NOT NULL,
            created_at TEXT NOT NULL,
            schema_version TEXT NOT NULL
        )
        """,
    )
    for statement in statements:
        connection.execute(statement)
    for statement in (
        "CREATE INDEX IF NOT EXISTS idx_reverification_runs_plan ON reverification_runs(new_plan_version_id,created_at)",
        "CREATE INDEX IF NOT EXISTS idx_reuse_decisions_run ON certificate_reuse_decisions(run_id,decision)",
        "CREATE INDEX IF NOT EXISTS idx_cache_decisions_run ON verification_cache_decisions(run_id,state)",
        "CREATE INDEX IF NOT EXISTS idx_equivalence_unsafe ON equivalence_results(unsafe_incremental_acceptance,created_at)",
    ):
        connection.execute(statement)
    for table in (
        "semantic_diffs",
        "reverification_scopes",
        "reverification_runs",
        "certificate_reuse_decisions",
        "verification_cache_decisions",
        "incremental_verification_results",
        "equivalence_results",
    ):
        connection.execute(
            f"CREATE TRIGGER IF NOT EXISTS prevent_{table}_update BEFORE UPDATE ON {table} BEGIN SELECT RAISE(ABORT, '{table} records are immutable'); END"
        )
        connection.execute(
            f"CREATE TRIGGER IF NOT EXISTS prevent_{table}_delete BEFORE DELETE ON {table} BEGIN SELECT RAISE(ABORT, '{table} records are immutable'); END"
        )


def _migration_checksum(value: bytes = b"a-cham-method-enablement-v1") -> str:
    return hashlib.sha256(value).hexdigest()


def apply_migrations(connection: sqlite3.Connection) -> list[str]:
    """Apply non-destructive A-CHAM migrations in ledger order."""
    if (
        connection.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='state_events'"
        ).fetchone()
        is None
    ):
        for statement in SCHEMA_STATEMENTS:
            connection.execute(statement)
    connection.execute(
        "CREATE TABLE IF NOT EXISTS a_cham_schema_migrations (migration_id TEXT PRIMARY KEY, schema_version TEXT NOT NULL, applied_at TEXT NOT NULL, checksum TEXT NOT NULL)"
    )
    applied = {
        row[0]
        for row in connection.execute(
            "SELECT migration_id FROM a_cham_schema_migrations"
        )
    }
    applied_now: list[str] = []
    if A_CHAM_MIGRATION_ID not in applied:
        try:
            connection.execute("BEGIN")
            _legacy_state_event_compatibility(connection)
            _create_tables(connection)
            _create_immutability_triggers(connection)
            connection.execute(
                "INSERT INTO a_cham_schema_migrations VALUES (?, ?, ?, ?)",
                (
                    A_CHAM_MIGRATION_ID,
                    A_CHAM_SCHEMA_VERSION,
                    _now(),
                    _migration_checksum(),
                ),
            )
            connection.commit()
            applied_now.append(A_CHAM_MIGRATION_ID)
        except Exception:
            connection.rollback()
            raise
    if ACTAH_GRAPH_MIGRATION_ID not in applied:
        try:
            connection.execute("BEGIN")
            _create_actah_graph_snapshots(connection)
            connection.execute(
                "INSERT INTO a_cham_schema_migrations VALUES (?, ?, ?, ?)",
                (
                    ACTAH_GRAPH_MIGRATION_ID,
                    ACTAH_GRAPH_SCHEMA_VERSION,
                    _now(),
                    _migration_checksum(b"a-cham-actah-graph-snapshots-v1"),
                ),
            )
            connection.commit()
            applied_now.append(ACTAH_GRAPH_MIGRATION_ID)
        except Exception:
            connection.rollback()
            raise
    if DEPENDENCY_COMPILER_MIGRATION_ID not in applied:
        try:
            connection.execute("BEGIN")
            _create_dependency_compilation_tables(connection)
            connection.execute(
                "INSERT INTO a_cham_schema_migrations VALUES (?, ?, ?, ?)",
                (
                    DEPENDENCY_COMPILER_MIGRATION_ID,
                    DEPENDENCY_COMPILER_SCHEMA_VERSION,
                    _now(),
                    _migration_checksum(b"a-cham-dependency-compiler-audit-v1"),
                ),
            )
            connection.commit()
            applied_now.append(DEPENDENCY_COMPILER_MIGRATION_ID)
        except Exception:
            connection.rollback()
            raise
    if INVALIDATION_MIGRATION_ID not in applied:
        try:
            connection.execute("BEGIN")
            _create_invalidation_tables(connection)
            connection.execute(
                "INSERT INTO a_cham_schema_migrations VALUES (?, ?, ?, ?)",
                (
                    INVALIDATION_MIGRATION_ID,
                    INVALIDATION_SCHEMA_VERSION,
                    _now(),
                    _migration_checksum(b"a-cham-invalidation-runs-v1"),
                ),
            )
            connection.commit()
            applied_now.append(INVALIDATION_MIGRATION_ID)
        except Exception:
            connection.rollback()
            raise
    if MODE_SELECTION_MIGRATION_ID not in applied:
        try:
            connection.execute("BEGIN")
            _create_mode_selection_tables(connection)
            connection.execute(
                "INSERT INTO a_cham_schema_migrations VALUES (?, ?, ?, ?)",
                (
                    MODE_SELECTION_MIGRATION_ID,
                    MODE_SELECTION_SCHEMA_VERSION,
                    _now(),
                    _migration_checksum(b"a-cham-mode-selection-runs-v1"),
                ),
            )
            connection.commit()
            applied_now.append(MODE_SELECTION_MIGRATION_ID)
        except Exception:
            connection.rollback()
            raise
    if MARP_REPAIR_MIGRATION_ID not in applied:
        try:
            connection.execute("BEGIN")
            _create_marp_repair_tables(connection)
            connection.execute(
                "INSERT INTO a_cham_schema_migrations VALUES (?, ?, ?, ?)",
                (
                    MARP_REPAIR_MIGRATION_ID,
                    MARP_REPAIR_SCHEMA_VERSION,
                    _now(),
                    _migration_checksum(b"a-cham-marp-repair-storage-v1"),
                ),
            )
            connection.commit()
            applied_now.append(MARP_REPAIR_MIGRATION_ID)
        except Exception:
            connection.rollback()
            raise
    if REVERIFICATION_MIGRATION_ID not in applied:
        try:
            connection.execute("BEGIN")
            _create_reverification_tables(connection)
            connection.execute(
                "INSERT INTO a_cham_schema_migrations VALUES (?, ?, ?, ?)",
                (
                    REVERIFICATION_MIGRATION_ID,
                    REVERIFICATION_SCHEMA_VERSION,
                    _now(),
                    _migration_checksum(b"a-cham-selective-reverification-v1"),
                ),
            )
            connection.commit()
            applied_now.append(REVERIFICATION_MIGRATION_ID)
        except Exception:
            connection.rollback()
            raise
    return applied_now


__all__ = [
    "ACTAH_GRAPH_MIGRATION_ID",
    "ACTAH_GRAPH_SCHEMA_VERSION",
    "A_CHAM_MIGRATION_ID",
    "A_CHAM_SCHEMA_VERSION",
    "DEPENDENCY_COMPILER_MIGRATION_ID",
    "DEPENDENCY_COMPILER_SCHEMA_VERSION",
    "INVALIDATION_MIGRATION_ID",
    "INVALIDATION_SCHEMA_VERSION",
    "MODE_SELECTION_MIGRATION_ID",
    "MODE_SELECTION_SCHEMA_VERSION",
    "MARP_REPAIR_MIGRATION_ID",
    "MARP_REPAIR_SCHEMA_VERSION",
    "REVERIFICATION_MIGRATION_ID",
    "REVERIFICATION_SCHEMA_VERSION",
    "apply_migrations",
]
