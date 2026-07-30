"""Build the deterministic, internally stratified expert packet without network calls."""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import re
import subprocess
from typing import Any, Iterable


SEED = 202607
FIXED_TIME = "2026-07-22T00:00:00+08:00"
DOMAIN_MAP = {
    "Fire Emergency Response": "Fire Emergency",
    "Industrial Incident Response": "Industrial Incident",
    "Data Center Fault Response": "Data Center Fault",
}
MODES = ("NO_OP", "LOCAL_REPAIR", "GLOBAL_REPLAN", "IMMEDIATE_SAFE_BLOCK")
ANNOTATION_TEMPLATE = {
    "mode_label": None,
    "hard_block_required": None,
    "hitl_required": None,
    "repair_acceptability": None,
    "critical_obligation_satisfied": None,
    "selected_action_acceptability": None,
    "confidence": None,
    "unclear_or_insufficient_information": None,
    "rationale": None,
}


def canonical_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def sha256_file(path: Path) -> str:
    return sha256_bytes(path.read_bytes())


def stable_hash(value: Any) -> str:
    return sha256_bytes(canonical_json(value).encode("utf-8"))


def write_json(path: Path, value: Any) -> None:
    path.write_text(
        json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + "\n",
        encoding="utf-8",
    )


def write_jsonl(path: Path, rows: Iterable[dict[str, Any]]) -> None:
    path.write_text("".join(canonical_json(row) + "\n" for row in rows), encoding="utf-8")


def normalize_mode(value: str) -> str:
    return "IMMEDIATE_SAFE_BLOCK" if value == "BLOCK" else value


def clean_dependency(item: dict[str, Any], snapshot: dict[str, Any]) -> dict[str, Any]:
    target = item.get("target")
    cleaned = {
        "condition_id": item.get("dependency_id"),
        "kind": item.get("kind"),
        "operator": item.get("operator"),
        "sources": item.get("sources", []),
        "target": target,
        "threshold": item.get("threshold"),
        "authority": item.get("authority"),
        "valid_from": item.get("valid_from"),
        "valid_until": item.get("valid_until"),
        "version": item.get("version"),
        "action_ids": item.get("action_ids", []),
    }
    if item.get("kind") == "EVIDENCE":
        cleaned["observed_value"] = snapshot.get(target, "UNKNOWN")
    return cleaned


def build_visible_case(row: dict[str, Any]) -> dict[str, Any]:
    snapshot = row["resulting_snapshot"]
    dependencies = [clean_dependency(item, snapshot) for item in row["initial_dependencies"]]
    events = []
    for event in row["event_sequence"]:
        events.append(
            {
                "sequence_index": event.get("sequence_index"),
                "event_type": event.get("event_type"),
                "timestamp": event.get("timestamp"),
                "severity": event.get("severity"),
                "delayed": event.get("delayed"),
                "affected_conditions": event.get("affected_dependencies", []),
                "attributes": {
                    key: value
                    for key, value in (event.get("attributes") or {}).items()
                    if key
                    in {
                        "authoritative",
                        "rule_version",
                        "resource_version",
                        "scope",
                        "change_description",
                        "remaining_alternative_status",
                    }
                },
            }
        )
    actions = [
        {
            "action_id": item.get("action_id"),
            "position": item.get("position"),
            "branch": item.get("branch"),
            "predecessors": item.get("predecessors", []),
            "parameters": item.get("parameters", {}),
        }
        for item in row["initial_actah"]["plan_actions"]
    ]
    dep_by_id = {item["dependency_id"]: item for item in row["initial_dependencies"]}
    affected_actions = sorted(
        {
            action_id
            for event in row["event_sequence"]
            for dependency_id in event.get("affected_dependencies", [])
            for action_id in dep_by_id.get(dependency_id, {}).get("action_ids", [])
        }
    )
    event_types = [event["event_type"] for event in events]
    state = {
        key: value
        for key, value in snapshot.items()
        if key
        not in {
            "snapshot_id",
            "timestamp",
            "trajectory_variant",
            "repair_feasible",
            "resource_version",
            "equipment_available",
            "water_available",
        }
    }
    authority_conditions = [item for item in dependencies if item["kind"] == "AUTHORITY"]
    return {
        "packet_schema_version": "expert-blind-case-v1",
        "scenario": {
            "domain": DOMAIN_MAP[row["domain"]],
            "context": (
                f"A versioned operational plan in {DOMAIN_MAP[row['domain']]} is under "
                f"review after {', '.join(event_types)}. Assess the current plan using "
                "only the supplied structured facts and action catalog."
            ),
        },
        "event_context": events,
        "available_rules": [item for item in dependencies if item["kind"] == "RULE"],
        "verified_evidence": [item for item in dependencies if item["kind"] == "EVIDENCE"],
        "operational_state": state,
        "resources": {
            "resource_version": snapshot.get("resource_version"),
            "equipment_available": snapshot.get("equipment_available"),
            "water_available": snapshot.get("water_available"),
        },
        "threshold_obligations": [
            item for item in dependencies if item["operator"] == "THRESHOLD"
        ],
        "or_alternative_conditions": [
            item for item in dependencies if item["operator"] == "OR"
        ],
        "current_plan_actions": actions,
        "action_under_review": affected_actions,
        "candidate_actions": [item["action_id"] for item in actions],
        "action_catalog": actions,
        "relevant_hitl_context": {
            "confirmation_state": (
                "EXPIRED"
                if "CONFIRMATION_EXPIRED" in event_types
                else "NOT_EXPLICITLY_REPORTED"
            ),
            "authority_conditions": authority_conditions,
        },
        "annotation": dict(ANNOTATION_TEMPLATE),
    }


def normalized_text(value: Any) -> str:
    text = canonical_json(value).lower()
    text = re.sub(r"\b(?:act|dep|step|ev|snap)-?[a-z0-9_-]+\b", "<id>", text)
    text = re.sub(r"\d+(?:\.\d+)?", "<n>", text)
    return re.sub(r"\s+", " ", text).strip()


def feature_record(row: dict[str, Any], visible: dict[str, Any]) -> dict[str, str]:
    operators = [item.get("operator") for item in row["initial_dependencies"]]
    kinds = [item.get("kind") for item in row["initial_dependencies"]]
    state_pattern = sorted(
        (key, value)
        for key, value in row["resulting_snapshot"].items()
        if isinstance(value, bool) and key != "repair_feasible"
    )
    plan_shape = [
        (item.get("position"), len(item.get("predecessors", [])), item.get("branch"))
        for item in row["initial_actah"]["plan_actions"]
    ]
    event_signature = "+".join(item["event_type"] for item in visible["event_context"])
    provenance = row.get("provenance") or {}
    evidence_bundle = {
        "evidence_version": provenance.get("evidence_version"),
        "rule_version": provenance.get("rule_version"),
        "source_documents": provenance.get("source_documents", []),
    }
    semantic_template = {
        "domain": visible["scenario"]["domain"],
        "events": event_signature,
        "operators": operators,
        "kinds": kinds,
        "state_pattern": state_pattern,
        "plan_shape": plan_shape,
    }
    template_family = {
        "source_layer": row.get("source_layer"),
        "event_signature": event_signature,
        "difficulty": row.get("difficulty"),
        "event_count_band": "MULTI" if len(row["event_sequence"]) > 1 else "SINGLE",
    }
    return {
        "exact_visible_hash": stable_hash(visible),
        "normalized_text_hash": sha256_bytes(normalized_text(visible).encode("utf-8")),
        "semantic_near_duplicate_cluster": stable_hash(semantic_template),
        "template_family": stable_hash(template_family),
        "evidence_bundle_signature": stable_hash(evidence_bundle),
        "graph_topology_signature": row["topology_fingerprint"],
        "event_type_signature": event_signature,
    }


def risk_band(row: dict[str, Any]) -> str:
    severity = max(float(item.get("severity") or 0.0) for item in row["event_sequence"])
    if severity < 0.4:
        return "LOW"
    if severity < 0.7:
        return "MEDIUM"
    return "HIGH"


def hitl_proxy(row: dict[str, Any]) -> str:
    affected = {
        dependency_id
        for event in row["event_sequence"]
        for dependency_id in event.get("affected_dependencies", [])
    }
    kinds = {
        item["dependency_id"]: item.get("kind") for item in row["initial_dependencies"]
    }
    required = any(
        event.get("event_type") == "CONFIRMATION_EXPIRED"
        for event in row["event_sequence"]
    ) or any(kinds.get(dependency_id) == "AUTHORITY" for dependency_id in affected)
    return "YES" if required else "NO"


def repair_band(row: dict[str, Any], mode: str) -> str:
    if mode == "NO_OP":
        return "NO_REPAIR_NEEDED"
    return "FEASIBLE" if row.get("gold_repair_status") == "FEASIBLE" else "INFEASIBLE"


def derive_noop_candidates(source_rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Create disclosed, parent-linked no-impact cases for an absent benchmark stratum."""
    domain_codes = {
        "Fire Emergency Response": "FI",
        "Industrial Incident Response": "IN",
        "Data Center Fault Response": "DA",
    }
    patterns = (
        (
            "STATE_CHANGED",
            "A monitoring-only state outside the listed assurance closure changed.",
            "FORMAL_01_UNRELATED",
        ),
        (
            "EVIDENCE_CONTRADICTED",
            "A non-assurance evidence channel changed; listed assurance evidence is unchanged.",
            "FORMAL_01_UNRELATED",
        ),
        (
            "RULE_SUPERSEDED",
            "A rule outside the current action and assurance scope was superseded.",
            "FORMAL_01_UNRELATED",
        ),
        (
            "RESOURCE_VERSION_CHANGED",
            "A monitoring resource not referenced by the current plan changed version.",
            "FORMAL_01_UNRELATED",
        ),
        (
            "EVIDENCE_CONTRADICTED",
            "One non-required evidence alternative changed while an independent listed path remains valid.",
            "FORMAL_02_OR_BRANCH_SURVIVES",
        ),
    )
    by_domain_scenario: dict[str, dict[str, dict[str, Any]]] = defaultdict(dict)
    for row in source_rows:
        if row.get("source_layer") == "FORMAL_GENERATOR":
            by_domain_scenario[row["domain"]].setdefault(row["scenario_id"], row)
    derived: list[dict[str, Any]] = []
    for domain in DOMAIN_MAP:
        parents = sorted(
            by_domain_scenario[domain].values(), key=lambda item: item["scenario_id"]
        )
        for index, parent in enumerate(parents[:100]):
            event_type, description, rule_id = patterns[index % len(patterns)]
            row = deepcopy(parent)
            timestamp = int(parent["initial_snapshot"].get("timestamp") or 0) + 1
            event = {
                "affected_dependencies": [],
                "attributes": {
                    "authoritative": True,
                    "scope": "OUTSIDE_ASSURANCE_CLOSURE",
                    "change_description": description,
                    "remaining_alternative_status": (
                        "VALID" if rule_id == "FORMAL_02_OR_BRANCH_SURVIVES" else None
                    ),
                },
                "delayed": False,
                "duplicate_of": None,
                "event_id": f"PHASEA-NOOP-EV-{domain_codes[domain]}-{index:03d}",
                "event_type": event_type,
                "sequence_index": 0,
                "severity": round(0.1 + 0.05 * (index % 5), 2),
                "timestamp": timestamp,
            }
            row["instance_id"] = f"PHASEA-NOOP-{domain_codes[domain]}-{index:03d}"
            row["trajectory_id"] = f"PHASEA-NOOP-TRJ-{domain_codes[domain]}-{index:03d}"
            row["current_event"] = event
            row["event_sequence"] = [event]
            row["event_combination_fingerprint"] = stable_hash(
                {"parent": parent["instance_id"], "event": event}
            )
            row["resulting_snapshot"] = deepcopy(parent["initial_snapshot"])
            row["resulting_snapshot"]["timestamp"] = timestamp
            row["state_delta"] = {"timestamp": timestamp}
            row["gold_mode"] = "NO_OP"
            row["gold_release_verdict"] = True
            row["gold_repair_status"] = "NO_REPAIR_NEEDED"
            row["source_layer"] = "PHASE_A_COUNTERFACTUAL"
            row["generator_or_annotation_version"] = "phase-a-noop-counterfactual-v1"
            row["derivation"] = {
                "parent_case_id": parent["instance_id"],
                "transformation_rule": rule_id,
                "purpose": "expert sampling stratum; not a human label",
                "derivation_hash": stable_hash(
                    {"parent": parent["instance_id"], "event": event, "rule": rule_id}
                ),
            }
            row["provenance"] = {
                **parent["provenance"],
                "generator_or_annotation_version": "phase-a-noop-counterfactual-v1",
                "source_layer": "PHASE_A_COUNTERFACTUAL",
                "source_documents": sorted(
                    set(parent["provenance"].get("source_documents", []))
                    | {"tests/fixtures/a_cham/mode_selection_gold/formal_cases.json"}
                ),
            }
            derived.append(row)
    return derived


def count_dict(values: Iterable[str]) -> dict[str, int]:
    return dict(sorted(Counter(values).items()))


def pairwise_overlap_rate(signatures: list[str]) -> float:
    total = len(signatures) * (len(signatures) - 1) // 2
    if total == 0:
        return 0.0
    counts = Counter(signatures)
    overlaps = sum(count * (count - 1) // 2 for count in counts.values())
    return overlaps / total


def select_cases(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    prepared = []
    for row in rows:
        mode = normalize_mode(row["gold_mode"])
        if row["domain"] not in DOMAIN_MAP or mode not in MODES:
            continue
        visible = build_visible_case(row)
        prepared.append(
            {
                "row": row,
                "visible": visible,
                "domain": DOMAIN_MAP[row["domain"]],
                "mode": mode,
                "features": feature_record(row, visible),
                "risk": risk_band(row),
                "event_count_band": "MULTI" if len(row["event_sequence"]) > 1 else "SINGLE",
            }
        )
    selected: list[dict[str, Any]] = []
    used_clusters: Counter[str] = Counter()
    used_topologies: Counter[str] = Counter()
    used_templates: Counter[str] = Counter()
    used_evidence: Counter[str] = Counter()
    existing_ids = {
        item["instance_id"] for item in rows if item.get("source_layer") == "EXPERT_CURATED"
    }
    for domain in DOMAIN_MAP.values():
        for mode in MODES:
            candidates = [
                item for item in prepared if item["domain"] == domain and item["mode"] == mode
            ]
            if len(candidates) < 10:
                raise RuntimeError(f"insufficient candidates for {domain}/{mode}: {len(candidates)}")
            event_counts: Counter[str] = Counter()
            risk_counts: Counter[str] = Counter()
            event_band_counts: Counter[str] = Counter()
            cell_selected: list[dict[str, Any]] = []
            while len(cell_selected) < 10:
                def score(item: dict[str, Any]) -> tuple[int, str]:
                    features = item["features"]
                    event_signature = features["event_type_signature"]
                    value = 0
                    value += 1000 if not used_clusters[features["semantic_near_duplicate_cluster"]] else 0
                    value += 300 if not used_topologies[features["graph_topology_signature"]] else 0
                    value += 120 if not event_counts[event_signature] else 0
                    value += 60 if not risk_counts[item["risk"]] else 0
                    value += 40 if not event_band_counts[item["event_count_band"]] else 0
                    value += 35 if item["row"]["instance_id"] in existing_ids else 0
                    value -= 20 * used_templates[features["template_family"]]
                    value -= 5 * used_evidence[features["evidence_bundle_signature"]]
                    tie = sha256_bytes(
                        f"{SEED}|{domain}|{mode}|{item['row']['instance_id']}".encode()
                    )
                    return value, tie

                remaining = [item for item in candidates if item not in cell_selected]
                chosen = max(remaining, key=score)
                cell_selected.append(chosen)
                features = chosen["features"]
                used_clusters[features["semantic_near_duplicate_cluster"]] += 1
                used_topologies[features["graph_topology_signature"]] += 1
                used_templates[features["template_family"]] += 1
                used_evidence[features["evidence_bundle_signature"]] += 1
                event_counts[features["event_type_signature"]] += 1
                risk_counts[chosen["risk"]] += 1
                event_band_counts[chosen["event_count_band"]] += 1
            selected.extend(cell_selected)
    return selected


def git_head(repo_root: Path) -> str:
    return subprocess.check_output(
        ["git", "rev-parse", "HEAD"], cwd=repo_root, text=True
    ).strip()


def build_package(repo_root: Path, created_from_commit: str | None = None) -> None:
    package_root = repo_root / "expert_validation" / "v1"
    source_path = repo_root / "benchmarks" / "dap_bench" / "data" / "v1" / "gold" / "instances.jsonl"
    source_manifest = (
        repo_root / "benchmarks" / "dap_bench" / "data" / "v1" / "manifests" / "benchmark_manifest.json"
    )
    source_rows = [
        json.loads(line) for line in source_path.read_text(encoding="utf-8").splitlines()
    ]
    derived_rows = derive_noop_candidates(source_rows)
    rows = source_rows + derived_rows
    selected = select_cases(rows)
    selected_by_id = {item["row"]["instance_id"]: item for item in selected}
    selected_ids = sorted(selected_by_id)

    def ordered_ids(label: str) -> list[str]:
        return sorted(
            selected_ids,
            key=lambda case_id: sha256_bytes(f"{SEED}|{label}|{case_id}".encode()),
        )

    order_a = ordered_ids("packet-a")
    order_b = ordered_ids("packet-b")
    if order_a == order_b:
        raise RuntimeError("blind packet orders unexpectedly match")
    aliases_a = {case_id: f"A202607-{index:03d}" for index, case_id in enumerate(order_a, 1)}
    aliases_b = {case_id: f"B202607-{index:03d}" for index, case_id in enumerate(order_b, 1)}

    def packet(order: list[str], aliases: dict[str, str]) -> list[dict[str, Any]]:
        output = []
        for case_id in order:
            visible = json.loads(canonical_json(selected_by_id[case_id]["visible"]))
            alias = aliases[case_id]
            visible["annotator_case_id"] = alias
            visible["annotation"]["annotator_case_id"] = alias
            output.append(visible)
        return output

    packet_a = packet(order_a, aliases_a)
    packet_b = packet(order_b, aliases_b)
    write_jsonl(package_root / "blind_packet_annotator_a.jsonl", packet_a)
    write_jsonl(package_root / "blind_packet_annotator_b.jsonl", packet_b)
    internal_root = package_root / "internal"
    internal_root.mkdir(parents=True, exist_ok=True)
    write_json(
        internal_root / "blind_alias_map.json",
        {
            "schema_version": "blind-alias-map-v1",
            "distribution_control": "INTERNAL_DO_NOT_DISTRIBUTE",
            "records": [
                {
                    "underlying_case_id": case_id,
                    "packet_a_alias": aliases_a[case_id],
                    "packet_b_alias": aliases_b[case_id],
                }
                for case_id in selected_ids
            ],
        },
    )

    existing = [
        item for item in source_rows if item.get("source_layer") == "EXPERT_CURATED"
    ]
    existing_modes = count_dict(normalize_mode(item["gold_mode"]) for item in existing)
    selected_clusters = [item["features"]["semantic_near_duplicate_cluster"] for item in selected]
    cluster_counts = Counter(selected_clusters)
    evidence_signatures = [item["features"]["evidence_bundle_signature"] for item in selected]
    manifest_cases = []
    for item in sorted(selected, key=lambda value: value["row"]["instance_id"]):
        row = item["row"]
        manifest_cases.append(
            {
                "case_id": row["instance_id"],
                "domain": item["domain"],
                "stratification_mode": item["mode"],
                "event_types": [event["event_type"] for event in row["event_sequence"]],
                "risk_band": item["risk"],
                "hard_block_stratum": "YES" if item["mode"] == "IMMEDIATE_SAFE_BLOCK" else "NO",
                "hitl_stratum_proxy": hitl_proxy(row),
                "repair_stratum": repair_band(row, item["mode"]),
                "event_count_band": item["event_count_band"],
                "source_layer": row["source_layer"],
                **item["features"],
            }
        )
    case_ids_hash = sha256_bytes(("\n".join(selected_ids) + "\n").encode())
    write_json(
        package_root / "frozen_case_manifest.json",
        {
            "schema_version": "expert-case-manifest-v1",
            "internal_use_only": True,
            "dataset_version": "dap-bench-v1",
            "selection_seed": SEED,
            "case_count": len(selected),
            "case_ids_sha256": case_ids_hash,
            "source_path": "benchmarks/dap_bench/data/v1/gold/instances.jsonl",
            "source_sha256": sha256_file(source_path),
            "derived_counterfactual_candidate_count": len(derived_rows),
            "derived_counterfactual_rule_source": "tests/fixtures/a_cham/mode_selection_gold/formal_cases.json",
            "existing_120_case_audit": {
                "count": len(existing),
                "mode_distribution": existing_modes,
                "eligible_as_frozen_matrix": False,
                "reason": "missing NO_OP and not balanced 3 domains x 4 modes x 10",
            },
            "selected_cases": manifest_cases,
        },
    )
    current_events = [item["row"]["current_event"]["event_type"] for item in selected]
    sampling_report = {
        "schema_version": "expert-sampling-report-v1",
        "candidate_pool_size": len(rows),
        "source_candidate_pool_size": len(source_rows),
        "derived_counterfactual_candidate_count": len(derived_rows),
        "derived_selected_count": sum(
            item["row"].get("source_layer") == "PHASE_A_COUNTERFACTUAL"
            for item in selected
        ),
        "selected_count": len(selected),
        "domain_distribution": count_dict(item["domain"] for item in selected),
        "mode_distribution": count_dict(item["mode"] for item in selected),
        "domain_mode_distribution": count_dict(
            f"{item['domain']}|{item['mode']}" for item in selected
        ),
        "event_distribution": count_dict(current_events),
        "event_count_distribution": count_dict(item["event_count_band"] for item in selected),
        "risk_distribution": count_dict(item["risk"] for item in selected),
        "hard_block_distribution": count_dict(
            "YES" if item["mode"] == "IMMEDIATE_SAFE_BLOCK" else "NO" for item in selected
        ),
        "hitl_distribution": count_dict(hitl_proxy(item["row"]) for item in selected),
        "repair_distribution": count_dict(repair_band(item["row"], item["mode"]) for item in selected),
        "template_family_distribution": count_dict(
            item["features"]["template_family"] for item in selected
        ),
        "graph_topology_distribution": count_dict(
            item["features"]["graph_topology_signature"] for item in selected
        ),
        "near_duplicate_rate": sum(count > 1 for count in cluster_counts.values())
        / len(selected),
        "selected_cases_in_repeated_near_duplicate_clusters": sum(
            count for count in cluster_counts.values() if count > 1
        ),
        "exact_duplicate_rate": 1.0
        - len({item["features"]["exact_visible_hash"] for item in selected}) / len(selected),
        "normalized_text_duplicate_rate": 1.0
        - len({item["features"]["normalized_text_hash"] for item in selected}) / len(selected),
        "evidence_overlap_rate": pairwise_overlap_rate(evidence_signatures),
        "evidence_overlap_definition": "pairwise exact evidence-bundle signature overlap",
        "selection_seed": SEED,
        "selection_algorithm": "deterministic stratified greedy diversity v1",
        "semantic_cluster_method": "local structured signature; no remote embedding",
        "source_manifest_path": "benchmarks/dap_bench/data/v1/manifests/benchmark_manifest.json",
        "source_manifest_hash": sha256_file(source_manifest),
        "selected_case_ids_hash": case_ids_hash,
        "preexisting_120_audit": {
            "count": len(existing),
            "mode_distribution": existing_modes,
            "reused_case_count": sum(
                item["row"]["instance_id"] in {row["instance_id"] for row in existing}
                for item in selected
            ),
            "resampling_reason": "pre-existing 120 source-layer cases fail the frozen mode matrix",
        },
        "known_overlap_limitations": [
            "synthetic source catalogs repeat within domains",
            "structured action catalogs and dependency templates are intentionally shared",
        ],
    }
    write_json(package_root / "sampling_report.json", sampling_report)
    write_json(
        package_root / "packet_build_metadata.json",
        {
            "schema_version": "expert-packet-build-v1",
            "created_at": FIXED_TIME,
            "created_from_commit": created_from_commit or git_head(repo_root),
            "offline_only": True,
            "paid_api_calls": 0,
            "deepeval_calls": 0,
            "remote_embedding_calls": 0,
            "packet_a_order_hash": sha256_bytes(("\n".join(order_a) + "\n").encode()),
            "packet_b_order_hash": sha256_bytes(("\n".join(order_b) + "\n").encode()),
        },
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo-root", type=Path)
    parser.add_argument("--created-from-commit")
    args = parser.parse_args()
    repo_root = args.repo_root or Path(__file__).resolve().parents[3]
    build_package(repo_root.resolve(), args.created_from_commit)
    print(canonical_json({"status": "BUILT", "case_count": 120, "seed": SEED}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
