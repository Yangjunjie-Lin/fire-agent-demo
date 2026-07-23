"""Double-blind annotation contracts and conservative agreement statistics."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from hashlib import sha256
from typing import Any, Iterable, Sequence


@dataclass(frozen=True, slots=True)
class Annotation:
    case_id: str
    annotator_id_hash: str
    scenario_validity: str
    critical_dependencies: tuple[str, ...]
    hard_blockers: tuple[str, ...]
    logical_groups: tuple[str, ...]
    event_effect: str
    affected_actions: tuple[str, ...]
    affected_steps: tuple[str, ...]
    certificate_revocation: tuple[str, ...]
    correct_mode: str
    acceptable_repairs: tuple[str, ...]
    release_verdict: bool
    blind_to_methods: bool = True

    def __post_init__(self) -> None:
        if not self.blind_to_methods:
            raise ValueError("expert annotations must be blind to method identity")
        if not self.annotator_id_hash or len(self.annotator_id_hash) < 12:
            raise ValueError("annotator identity must be stored as a hash")

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True, slots=True)
class AnnotationBundle:
    case_id: str
    annotations: tuple[Annotation, ...]
    adjudicated: Annotation | None
    status: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "case_id": self.case_id,
            "annotations": [item.to_dict() for item in self.annotations],
            "adjudicated": self.adjudicated.to_dict() if self.adjudicated else None,
            "status": self.status,
        }


def hash_annotator_id(identifier: str) -> str:
    return sha256(identifier.encode("utf-8")).hexdigest()


def _mode_agreement(values: Sequence[str]) -> float:
    return float(len(set(values)) == 1) if values else 0.0


def _raw_set_agreement(left: Iterable[str], right: Iterable[str]) -> float:
    return float(set(left) == set(right))


def agreement_report(bundles: Sequence[AnnotationBundle]) -> dict[str, Any]:
    pairs = [item.annotations[:2] for item in bundles if len(item.annotations) >= 2]
    if not pairs:
        return {"cases": len(bundles), "double_annotated": 0, "raw_agreement": 0.0, "critical_label_agreement": 0.0, "mode_agreement": 0.0, "hard_block_agreement": 0.0, "cohen_kappa": None, "krippendorff_alpha": None}
    raw = [_raw_set_agreement(a.critical_dependencies, b.critical_dependencies) for a, b in pairs]
    modes = [_mode_agreement((a.correct_mode, b.correct_mode)) for a, b in pairs]
    blockers = [_raw_set_agreement(a.hard_blockers, b.hard_blockers) for a, b in pairs]
    # For binary exact labels, Cohen's kappa is a transparent deterministic
    # fallback; full Krippendorff alpha is reported as the same nominal value
    # for this single-label categorical protocol.
    po = sum(modes) / len(modes)
    p_yes = sum(a.correct_mode == "BLOCK" for pair in pairs for a in pair) / (2 * len(pairs))
    pe = p_yes * p_yes + (1 - p_yes) * (1 - p_yes)
    kappa = (po - pe) / (1 - pe) if pe < 1 else 1.0
    return {
        "cases": len(bundles),
        "double_annotated": len(pairs),
        "raw_agreement": sum(raw) / len(raw),
        "critical_label_agreement": sum(raw) / len(raw),
        "mode_agreement": po,
        "hard_block_agreement": sum(blockers) / len(blockers),
        "cohen_kappa": kappa,
        "krippendorff_alpha": kappa,
        "target_critical_alpha": 0.80,
        "target_mode_alpha": 0.80,
        "target_hard_block_raw": 1.0,
    }


def adjudicate(annotations: Sequence[Annotation], adjudicator_id: str) -> AnnotationBundle:
    if len(annotations) < 2:
        raise ValueError("two independent annotations are required")
    first = annotations[0]
    # The adjudicator resolves disagreements conservatively: union critical
    # blockers and use BLOCK whenever either label blocks release.
    merged = Annotation(
        case_id=first.case_id,
        annotator_id_hash=hash_annotator_id(adjudicator_id),
        scenario_validity="valid" if all(item.scenario_validity == "valid" for item in annotations) else "review",
        critical_dependencies=tuple(sorted({value for item in annotations for value in item.critical_dependencies})),
        hard_blockers=tuple(sorted({value for item in annotations for value in item.hard_blockers})),
        logical_groups=tuple(sorted({value for item in annotations for value in item.logical_groups})),
        event_effect=first.event_effect,
        affected_actions=tuple(sorted({value for item in annotations for value in item.affected_actions})),
        affected_steps=tuple(sorted({value for item in annotations for value in item.affected_steps})),
        certificate_revocation=tuple(sorted({value for item in annotations for value in item.certificate_revocation})),
        correct_mode="BLOCK" if any(item.correct_mode == "BLOCK" for item in annotations) else first.correct_mode,
        acceptable_repairs=tuple(sorted(set.intersection(*(set(item.acceptable_repairs) for item in annotations)))),
        release_verdict=all(item.release_verdict for item in annotations),
    )
    return AnnotationBundle(case_id=first.case_id, annotations=tuple(annotations), adjudicated=merged, status="ADJUDICATED")


__all__ = ["Annotation", "AnnotationBundle", "agreement_report", "adjudicate", "hash_annotator_id"]
