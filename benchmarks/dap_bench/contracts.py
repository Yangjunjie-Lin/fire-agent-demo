"""Stable DAP-Bench contracts and schema-level validation.

This module is intentionally self contained.  In particular it does not
import any A-CHAM implementation and it never resolves gold through a
runtime adapter.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
import hashlib
import json
from typing import Any, Mapping, Sequence

SCHEMA_VERSION = "dap-bench-instance-v1"
PREDICTION_SCHEMA_VERSION = "dap-bench-prediction-v1"
RESULT_SCHEMA_VERSION = "dap-bench-result-v1"
PROVENANCE_SCHEMA_VERSION = "dap-bench-provenance-v1"

DOMAINS = (
    "Fire Emergency Response",
    "Industrial Incident Response",
    "Data Center Fault Response",
)
SOURCE_LAYERS = ("FORMAL_GENERATOR", "SIMULATION", "EXPERT_CURATED")
GOLD_LAYERS = ("ORACLE_GOLD", "EXPERT_GOLD", "DERIVED_GOLD", "UNKNOWN_GOLD")
SPLITS = (
    "train",
    "development",
    "unseen_topology_test",
    "unseen_event_combination_test",
    "unseen_rule_version_test",
    "cross_domain_test",
    "hidden_final_test",
)
EVENT_TYPES = (
    "STATE_CHANGED",
    "STATE_EXPIRED",
    "SENSOR_CONFLICT",
    "EVIDENCE_CONTRADICTED",
    "RULE_SUPERSEDED",
    "CONFIRMATION_EXPIRED",
    "RESOURCE_VERSION_CHANGED",
    "HARD_BLOCK_ACTIVATED",
)
MODES = ("NO_OP", "LOCAL_REPAIR", "GLOBAL_REPLAN", "BLOCK")
REPAIR_STATUSES = ("NOT_REQUIRED", "FEASIBLE", "INFEASIBLE")


class DAPBenchValidationError(ValueError):
    """Raised when a benchmark contract is malformed."""


def _json(value: Any) -> Any:
    if isinstance(value, bytes):
        return {"__bytes_sha256__": hashlib.sha256(value).hexdigest(), "length": len(value)}
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, Mapping):
        return {str(key): _json(item) for key, item in value.items()}
    if isinstance(value, (tuple, list)):
        return [_json(item) for item in value]
    if hasattr(value, "to_dict"):
        return value.to_dict()
    return value


def canonical_json(value: Any) -> str:
    return json.dumps(_json(value), ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def stable_hash(value: Any) -> str:
    return hashlib.sha256(canonical_json(value).encode("utf-8")).hexdigest()


def _require_text(value: Any, field_name: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise DAPBenchValidationError(f"{field_name} must be non-empty text")


def _unique_text(values: Sequence[str], field_name: str) -> tuple[str, ...]:
    result = tuple(str(item) for item in values)
    if len(result) != len(set(result)):
        raise DAPBenchValidationError(f"{field_name} must contain unique values")
    for item in result:
        _require_text(item, field_name)
    return result


@dataclass(frozen=True, slots=True)
class Provenance:
    source_layer: str
    generator_or_annotation_version: str
    source_documents: tuple[str, ...]
    rule_version: str
    evidence_version: str
    state_simulator_version: str
    timestamp: str
    license: str
    privacy: str
    checksum: str
    schema_version: str = PROVENANCE_SCHEMA_VERSION

    def __post_init__(self) -> None:
        if self.source_layer not in SOURCE_LAYERS:
            raise DAPBenchValidationError(f"unknown provenance source layer: {self.source_layer}")
        for name in (
            "generator_or_annotation_version",
            "rule_version",
            "evidence_version",
            "state_simulator_version",
            "timestamp",
            "license",
            "privacy",
            "checksum",
        ):
            _require_text(getattr(self, name), f"provenance.{name}")
        _unique_text(self.source_documents, "provenance.source_documents")
        if self.schema_version != PROVENANCE_SCHEMA_VERSION:
            raise DAPBenchValidationError("unsupported provenance schema")

    def to_dict(self) -> dict[str, Any]:
        return _json(asdict(self))


@dataclass(frozen=True, slots=True)
class Event:
    event_id: str
    event_type: str
    timestamp: int
    severity: float
    affected_dependencies: tuple[str, ...]
    attributes: dict[str, Any] = field(default_factory=dict)
    sequence_index: int = 0
    delayed: bool = False
    duplicate_of: str | None = None

    def __post_init__(self) -> None:
        _require_text(self.event_id, "event_id")
        if self.event_type not in EVENT_TYPES:
            raise DAPBenchValidationError(f"unknown event type: {self.event_type}")
        if self.timestamp < 0 or self.sequence_index < 0:
            raise DAPBenchValidationError("event timestamp/index must be non-negative")
        if not 0.0 <= float(self.severity) <= 1.0:
            raise DAPBenchValidationError("event severity must be in [0, 1]")
        _unique_text(self.affected_dependencies, "event.affected_dependencies")
        if self.duplicate_of is not None:
            _require_text(self.duplicate_of, "event.duplicate_of")
        canonical_json(self.attributes)

    def to_dict(self) -> dict[str, Any]:
        return _json(asdict(self))

    @classmethod
    def from_dict(cls, value: Mapping[str, Any]) -> "Event":
        return cls(
            event_id=str(value["event_id"]),
            event_type=str(value["event_type"]),
            timestamp=int(value["timestamp"]),
            severity=float(value["severity"]),
            affected_dependencies=tuple(value.get("affected_dependencies", ())),
            attributes=dict(value.get("attributes", {})),
            sequence_index=int(value.get("sequence_index", 0)),
            delayed=bool(value.get("delayed", False)),
            duplicate_of=value.get("duplicate_of"),
        )


def _mapping_tuple(values: Sequence[Mapping[str, Any]], field_name: str) -> tuple[dict[str, Any], ...]:
    tuple_fields = {"action_ids", "sources", "predecessors", "dependency_ids", "affected_dependencies"}
    result = []
    for value in values:
        item = dict(value)
        for key in tuple_fields:
            if key in item and isinstance(item[key], list):
                item[key] = tuple(item[key])
        result.append(item)
    result = tuple(result)
    for value in result:
        canonical_json(value)
    return result


@dataclass(frozen=True, slots=True)
class DAPBenchInstance:
    instance_id: str
    domain: str
    source_layer: str
    scenario_id: str
    trajectory_id: str
    trajectory_step: int
    initial_snapshot: dict[str, Any]
    initial_plan_version: str
    initial_dependencies: tuple[dict[str, Any], ...]
    initial_actah: dict[str, Any]
    initial_certificates: tuple[dict[str, Any], ...]
    event_sequence: tuple[Event, ...]
    current_event: Event
    resulting_snapshot: dict[str, Any]
    state_delta: dict[str, Any]
    gold_direct_invalidations: tuple[str, ...]
    gold_affected_dependencies: tuple[str, ...]
    gold_affected_obligations: tuple[str, ...]
    gold_affected_actions: tuple[str, ...]
    gold_affected_steps: tuple[str, ...]
    gold_revoked_certificates: tuple[str, ...]
    gold_mode: str
    gold_repair_status: str
    gold_allowed_repairs: tuple[str, ...]
    gold_forbidden_repairs: tuple[str, ...]
    gold_optimal_cost: float | None
    gold_release_verdict: bool | None
    gold_reverification_scope: tuple[str, ...]
    gold_full_verification_result: dict[str, Any]
    gold_layers: dict[str, str]
    provenance: Provenance
    generation_manifest: dict[str, Any]
    generator_or_annotation_version: str
    split: str
    schema_version: str = SCHEMA_VERSION
    adversarial: bool = False
    difficulty: str = "medium"
    topology_fingerprint: str = ""
    event_combination_fingerprint: str = ""

    def __post_init__(self) -> None:
        for field_name in ("instance_id", "scenario_id", "trajectory_id", "initial_plan_version", "generator_or_annotation_version"):
            _require_text(getattr(self, field_name), field_name)
        if self.domain not in DOMAINS:
            raise DAPBenchValidationError(f"unknown domain: {self.domain}")
        if self.source_layer not in SOURCE_LAYERS:
            raise DAPBenchValidationError(f"unknown source layer: {self.source_layer}")
        if self.provenance.source_layer != self.source_layer:
            raise DAPBenchValidationError("provenance/source_layer mismatch")
        if self.split not in SPLITS:
            raise DAPBenchValidationError(f"unknown split: {self.split}")
        if self.schema_version != SCHEMA_VERSION:
            raise DAPBenchValidationError("unsupported instance schema")
        if self.trajectory_step < 0 or not self.event_sequence:
            raise DAPBenchValidationError("trajectory must contain an event sequence")
        sequence_ids = {event.event_id for event in self.event_sequence}
        if self.current_event.event_id not in sequence_ids:
            raise DAPBenchValidationError("current event is not in event sequence")
        _mapping_tuple(self.initial_dependencies, "initial_dependencies")
        _mapping_tuple(self.initial_certificates, "initial_certificates")
        for name in (
            "gold_direct_invalidations",
            "gold_affected_dependencies",
            "gold_affected_obligations",
            "gold_affected_actions",
            "gold_affected_steps",
            "gold_revoked_certificates",
            "gold_allowed_repairs",
            "gold_forbidden_repairs",
            "gold_reverification_scope",
        ):
            _unique_text(getattr(self, name), name)
        if self.gold_mode not in MODES:
            raise DAPBenchValidationError(f"unknown gold mode: {self.gold_mode}")
        if self.gold_repair_status not in REPAIR_STATUSES:
            raise DAPBenchValidationError(f"unknown repair status: {self.gold_repair_status}")
        if self.gold_optimal_cost is not None and self.gold_optimal_cost < 0:
            raise DAPBenchValidationError("gold_optimal_cost must be non-negative")
        for key, layer in self.gold_layers.items():
            _require_text(key, "gold_layers key")
            if layer not in GOLD_LAYERS:
                raise DAPBenchValidationError(f"unknown gold layer: {layer}")
        if not self.gold_layers:
            raise DAPBenchValidationError("gold_layers cannot be empty")
        canonical_json(self.initial_snapshot)
        canonical_json(self.initial_actah)
        canonical_json(self.resulting_snapshot)
        canonical_json(self.state_delta)
        canonical_json(self.gold_full_verification_result)
        canonical_json(self.generation_manifest)
        if "seed" not in self.generation_manifest or "config" not in self.generation_manifest:
            raise DAPBenchValidationError("generation_manifest must contain seed and config")
        if self.difficulty not in {"easy", "medium", "hard", "boundary"}:
            raise DAPBenchValidationError("invalid difficulty")
        _require_text(self.topology_fingerprint, "topology_fingerprint")
        _require_text(self.event_combination_fingerprint, "event_combination_fingerprint")

    def to_dict(self, *, include_gold: bool = True) -> dict[str, Any]:
        payload = _json(asdict(self))
        payload["event_sequence"] = [item.to_dict() for item in self.event_sequence]
        payload["current_event"] = self.current_event.to_dict()
        payload["provenance"] = self.provenance.to_dict()
        if not include_gold:
            for key in list(payload):
                if key.startswith("gold_"):
                    payload.pop(key, None)
            payload.pop("gold_layers", None)
        return payload

    def method_view(self) -> dict[str, Any]:
        """Public input given to methods; gold fields are structurally absent."""
        return self.to_dict(include_gold=False)

    def checksum(self) -> str:
        return stable_hash(self.to_dict())

    def content_checksum(self) -> str:
        """Hash semantic content while excluding the self-referential checksum."""
        payload = self.to_dict()
        payload["provenance"] = dict(payload["provenance"])
        payload["provenance"]["checksum"] = ""
        return stable_hash(payload)

    @classmethod
    def from_dict(cls, value: Mapping[str, Any]) -> "DAPBenchInstance":
        data = dict(value)
        data["event_sequence"] = tuple(Event.from_dict(item) for item in data["event_sequence"])
        data["current_event"] = Event.from_dict(data["current_event"])
        p = data["provenance"]
        p = dict(p)
        p["source_documents"] = tuple(p.get("source_documents", ()))
        data["provenance"] = Provenance(**p)
        for key in (
            "initial_dependencies",
            "initial_certificates",
            "gold_direct_invalidations",
            "gold_affected_dependencies",
            "gold_affected_obligations",
            "gold_affected_actions",
            "gold_affected_steps",
            "gold_revoked_certificates",
            "gold_allowed_repairs",
            "gold_forbidden_repairs",
            "gold_reverification_scope",
        ):
            if key in data and isinstance(data[key], list):
                data[key] = tuple(data[key])
        if isinstance(data.get("initial_dependencies"), tuple):
            data["initial_dependencies"] = _mapping_tuple(data["initial_dependencies"], "initial_dependencies")
        if isinstance(data.get("initial_certificates"), tuple):
            data["initial_certificates"] = _mapping_tuple(data["initial_certificates"], "initial_certificates")
        actah = data.get("initial_actah")
        if isinstance(actah, dict) and isinstance(actah.get("plan_actions"), list):
            actah = dict(actah)
            actah["plan_actions"] = list(_mapping_tuple(actah["plan_actions"], "initial_actah.plan_actions"))
            data["initial_actah"] = actah
        return cls(**data)


@dataclass(frozen=True, slots=True)
class DAPBenchPrediction:
    instance_id: str
    method_id: str
    mode: str
    repair_status: str
    affected_dependencies: tuple[str, ...] = ()
    affected_actions: tuple[str, ...] = ()
    affected_steps: tuple[str, ...] = ()
    revoked_certificates: tuple[str, ...] = ()
    reverification_scope: tuple[str, ...] = ()
    release_verdict: bool = False
    hard_obligation_coverage: float = 0.0
    explanation: str = ""
    evidence_ids: tuple[str, ...] = ()
    latency_ms: float = 0.0
    tokens: int = 0
    tool_calls: int = 0
    solver_calls: int = 0
    fallback: bool = False
    error: str | None = None
    schema_version: str = PREDICTION_SCHEMA_VERSION

    def __post_init__(self) -> None:
        _require_text(self.instance_id, "prediction.instance_id")
        _require_text(self.method_id, "prediction.method_id")
        if self.mode not in MODES or self.repair_status not in REPAIR_STATUSES:
            raise DAPBenchValidationError("invalid prediction mode/repair status")
        if not 0.0 <= self.hard_obligation_coverage <= 1.0:
            raise DAPBenchValidationError("hard_obligation_coverage must be in [0,1]")
        if min(self.latency_ms, self.tokens, self.tool_calls, self.solver_calls) < 0:
            raise DAPBenchValidationError("prediction resource values must be non-negative")
        for name in ("affected_dependencies", "affected_actions", "affected_steps", "revoked_certificates", "reverification_scope", "evidence_ids"):
            _unique_text(getattr(self, name), f"prediction.{name}")
        if self.schema_version != PREDICTION_SCHEMA_VERSION:
            raise DAPBenchValidationError("unsupported prediction schema")

    def to_dict(self) -> dict[str, Any]:
        return _json(asdict(self))


@dataclass(frozen=True, slots=True)
class DAPBenchResult:
    instance_id: str
    method_id: str
    safety: dict[str, Any]
    mode: dict[str, Any]
    repair: dict[str, Any]
    reverification: dict[str, Any]
    efficiency: dict[str, Any]
    errors: tuple[str, ...] = ()
    evaluator_version: str = "dap-evaluator-1.0.0"
    schema_version: str = RESULT_SCHEMA_VERSION

    def __post_init__(self) -> None:
        _require_text(self.instance_id, "result.instance_id")
        _require_text(self.method_id, "result.method_id")
        for name in ("safety", "mode", "repair", "reverification", "efficiency"):
            canonical_json(getattr(self, name))
        _unique_text(self.errors, "result.errors")
        if self.schema_version != RESULT_SCHEMA_VERSION:
            raise DAPBenchValidationError("unsupported result schema")

    def to_dict(self) -> dict[str, Any]:
        return _json(asdict(self))


def validate_instance(value: DAPBenchInstance | Mapping[str, Any]) -> list[str]:
    """Return all contract errors without mutating input."""
    try:
        instance = value if isinstance(value, DAPBenchInstance) else DAPBenchInstance.from_dict(value)
        if instance.provenance.checksum != instance.content_checksum():
            return ["provenance checksum mismatch"]
    except (DAPBenchValidationError, KeyError, TypeError, ValueError) as exc:
        return [str(exc)]
    return []


def build_provenance(
    *,
    source_layer: str,
    version: str,
    source_documents: Sequence[str],
    rule_version: str,
    evidence_version: str,
    state_simulator_version: str,
    payload: Mapping[str, Any],
    license: str = "CC-BY-4.0-derived-synthetic",
    privacy: str = "synthetic; no personal data",
    timestamp: str | None = None,
) -> Provenance:
    checksum = stable_hash(payload)
    return Provenance(
        source_layer=source_layer,
        generator_or_annotation_version=version,
        source_documents=tuple(source_documents),
        rule_version=rule_version,
        evidence_version=evidence_version,
        state_simulator_version=state_simulator_version,
        timestamp=timestamp or datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        license=license,
        privacy=privacy,
        checksum=checksum,
    )


__all__ = [
    "DAPBenchValidationError",
    "DAPBenchInstance",
    "DAPBenchPrediction",
    "DAPBenchResult",
    "DOMAINS",
    "EVENT_TYPES",
    "GOLD_LAYERS",
    "MODES",
    "PREDICTION_SCHEMA_VERSION",
    "Provenance",
    "REPAIR_STATUSES",
    "RESULT_SCHEMA_VERSION",
    "SCHEMA_VERSION",
    "SPLITS",
    "Event",
    "build_provenance",
    "canonical_json",
    "stable_hash",
    "validate_instance",
]
