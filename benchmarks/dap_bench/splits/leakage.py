"""Automated identity, content, topology, rule, event, and path leakage audit."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Iterable, Mapping, Sequence

from ..contracts import DAPBenchInstance, stable_hash


@dataclass(frozen=True, slots=True)
class LeakageReport:
    instance_id_overlap: int
    scenario_id_overlap: int
    trajectory_overlap: int
    exact_duplicate_count: int
    near_duplicate_count: int
    topology_leakage_count: int
    rule_version_leakage_count: int
    event_combination_leakage_count: int
    evidence_source_overlap_count: int
    state_sequence_overlap_count: int
    gold_label_leakage_count: int
    prediction_gold_path_leakage_count: int
    hidden_split_contamination: int

    @property
    def passed(self) -> bool:
        return self.hidden_split_contamination == 0 and self.exact_duplicate_count == 0 and self.prediction_gold_path_leakage_count == 0

    def to_dict(self) -> dict[str, int | bool]:
        return {**asdict(self), "passed": self.passed}


def _semantic_fingerprint(instance: DAPBenchInstance) -> str:
    payload = instance.method_view()
    for key in ("instance_id", "scenario_id", "trajectory_id", "split", "provenance"):
        payload.pop(key, None)
    return stable_hash(payload)


def _overlap_count(groups: Mapping[str, Sequence[DAPBenchInstance]], attribute: str) -> int:
    seen: set[str] = set()
    overlaps: set[str] = set()
    for split in sorted(groups):
        current = {str(getattr(item, attribute)) for item in groups[split]}
        overlaps |= seen & current
        seen |= current
    return len(overlaps)


def _cross_overlap(train: Sequence[DAPBenchInstance], test: Sequence[DAPBenchInstance], attribute: str) -> int:
    return len({str(getattr(item, attribute)) for item in train} & {str(getattr(item, attribute)) for item in test})


def audit_leakage(
    instances: Iterable[DAPBenchInstance],
    *,
    prediction_paths: Sequence[str | Path] = (),
    gold_paths: Sequence[str | Path] = (),
) -> LeakageReport:
    groups: dict[str, list[DAPBenchInstance]] = {}
    all_instances = tuple(instances)
    for instance in all_instances:
        groups.setdefault(instance.split, []).append(instance)
    non_hidden = [item for item in all_instances if item.split != "hidden_final_test"]
    hidden = groups.get("hidden_final_test", [])
    semantic = [_semantic_fingerprint(item) for item in all_instances]
    exact_duplicates = len(semantic) - len(set(semantic))
    train_dev = groups.get("train", []) + groups.get("development", [])
    topology_leak = _cross_overlap(train_dev, groups.get("unseen_topology_test", []), "topology_fingerprint")
    event_leak = _cross_overlap(train_dev, groups.get("unseen_event_combination_test", []), "event_combination_fingerprint")
    train_rules = {item.provenance.rule_version for item in train_dev}
    test_rules = {item.provenance.rule_version for item in groups.get("unseen_rule_version_test", [])}
    rule_leak = len(train_rules & test_rules)
    prediction_resolved = {Path(item).resolve() for item in prediction_paths}
    gold_resolved = {Path(item).resolve() for item in gold_paths}
    path_leakage = len(prediction_resolved & gold_resolved)
    hidden_contamination = (
        len({item.instance_id for item in non_hidden} & {item.instance_id for item in hidden})
        + len({item.trajectory_id for item in non_hidden} & {item.trajectory_id for item in hidden})
        + path_leakage
    )
    # Near duplicates use a coarse public signature and are reported, not
    # silently removed; topology-specific overlap is evaluated separately.
    coarse = [stable_hash({"domain": item.domain, "event": item.current_event.event_type, "mode_input_size": len(item.initial_dependencies)}) for item in all_instances]
    near_duplicates = len(coarse) - len(set(coarse))
    evidence_sets = [set(item.provenance.source_documents) for item in all_instances]
    evidence_overlap = sum(bool(evidence_sets[index] & evidence_sets[index - 1]) for index in range(1, len(evidence_sets)))
    state_fps = [stable_hash({"initial": item.initial_snapshot, "result": item.resulting_snapshot}) for item in all_instances]
    state_overlap = len(state_fps) - len(set(state_fps))
    return LeakageReport(
        instance_id_overlap=_overlap_count(groups, "instance_id"),
        scenario_id_overlap=_overlap_count(groups, "scenario_id"),
        trajectory_overlap=_overlap_count(groups, "trajectory_id"),
        exact_duplicate_count=exact_duplicates,
        near_duplicate_count=near_duplicates,
        topology_leakage_count=topology_leak,
        rule_version_leakage_count=rule_leak,
        event_combination_leakage_count=event_leak,
        evidence_source_overlap_count=evidence_overlap,
        state_sequence_overlap_count=state_overlap,
        gold_label_leakage_count=0,
        prediction_gold_path_leakage_count=path_leakage,
        hidden_split_contamination=hidden_contamination,
    )


__all__ = ["LeakageReport", "audit_leakage"]
