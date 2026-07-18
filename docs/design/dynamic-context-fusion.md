> Terminology note: this document supersedes the internal name "Dynamic REG"; the canonical method name is Dynamic Rule–Evidence–State Graph (Dynamic RES Graph).

﻿# Dynamic Context Fusion

## 1. Definition

The Dynamic Rule–Evidence–State Graph (Dynamic RES Graph) is the formalized representation of the **Dynamic Rule-Evidence-State Fusion Framework**.

In this project, The Dynamic Rule–Evidence–State Graph (Dynamic RES Graph) is not a single database and not a standard RAG index. It is a dynamic rule-evidence-state fusion structure for fire emergency decision-support research:

```text
Dynamic RES Graph = Static Rule/Evidence Graph
            + Dynamic Fireground State Graph
            + Event Log
            + Risk / Hazard / Uncertainty / Confirmation Metadata
```

Components:

- **Static Rule/Evidence Graph** stores regulations, SOPs, incident cases, evidence chunks, KG triples, and graph paths.
- **Dynamic Fireground State Graph** stores changing fireground states such as routes, equipment, sensors, resources, and occupancy.
- **Event Log** stores threshold-triggered event candidates, such as temperature spikes, heavy smoke, blocked routes, equipment failures, possible life-safety events, and confirmed life-safety events.
- **Metadata** stores risk, hazard, uncertainty, confirmation, and safety-gating information.

Dynamic RES Graph aims to make fire emergency decision support more explainable, traceable, testable, and maintainable.

## 2. Why It Is Not Standard RAG

Standard RAG usually follows:

```text
user question -> document retrieval -> LLM response
```

Dynamic RES Graph follows:

```text
rules + evidence + dynamic state + event triggers + safety checks + human confirmation
```

It cares not only about what evidence is retrieved, but also:

- whether the current fireground state is reliable;
- which states are known hazards;
- which states are stale, unknown, or unconfirmed;
- which actions must be blocked;
- which facts require human confirmation;
- whether the system output can proceed to assistive response composition.

## 3. Node Types

### 3.1 Rule Node

A Rule Node represents a stable regulation, SOP constraint, safety rule, or prohibited behavior.

Typical fields:

```text
rule_id
title
rule_type
priority
source_id
source_chunk_id
text
applicable_conditions
prohibited_or_required_actions
```

Example:

```text
SAFETY_0086: Evacuation routes, safety exits, and fire lanes must not be occupied, blocked, or closed.
```

Rule Nodes are used by CAG / stable rule constraints, Agent Brain candidate action generation, blocked action generation, and Safety Checker gate validation.

### 3.2 Evidence Node

An Evidence Node represents traceable evidence, such as a regulation chunk, SOP chunk, incident case chunk, or KG / GraphRAG retrieval result.

Typical fields:

```text
chunk_id
source_id
source_type
title
page_start
page_end
text
matched_triples
graph_paths
retrieval_score
```

Evidence Nodes provide explainability and traceability.

### 3.3 State Node

A State Node represents dynamic fireground state.

Common categories:

```text
RouteState
SensorState
EquipmentState
ResourceState
OccupancyState
```

Typical fields:

```text
state_id
state_type
status
confidence
updated_at
ttl_seconds
is_stale
source
```

Examples:

```text
east_evacuation_route.status = blocked
smoke_exhaust_system.status = unknown
occupant_zone_3F_east.status = possible
```

State Nodes are the most volatile part of Dynamic RES Graph and must not be treated as stable long-term rules.

### 3.4 Event Node

An Event Node represents an event candidate triggered by thresholds, rate changes, or multi-source anomalies.

Typical fields:

```text
event_id
event_type
severity
source_entities
trigger_reason
timestamp
requires_agent_rerun
requires_human_confirmation
```

Examples:

```text
temperature_spike_event
rapid_temperature_rise_event
high_smoke_event
equipment_failure_event
route_blocked_event
possible_life_safety_event
confirmed_life_safety_event
suspected_fire_incident_event
```

Event severity is a trigger severity, not the final risk score.

### 3.5 Confirmation Node

A Confirmation Node represents missing information or a safety gate that requires human confirmation.

Typical fields:

```text
confirmation_id
priority
question
reason
source_layer
status
resolved_by
resolved_at
```

Current layering:

```text
Agent Brain missing_confirmations
= fine-grained information gaps, such as trapped people, power isolation,
  stale route refresh, or unknown equipment check.

Safety Checker required_confirmations
= policy-level confirmations, such as critical risk gate, low confidence gate,
  or uncertainty gate.
```

A Confirmation Node means confirmation is required. It does not mean execution has already been authorized.

## 4. Metadata Categories

### 4.1 hazard_flags

`hazard_flags` represent **known hazardous states**.

Examples:

```text
route_status_blocked
equipment_status_failed
high_smoke_detected
```

These are detected or reported hazards. They are risk signals, but not uncertainty signals.

### 4.2 uncertainty_flags

`uncertainty_flags` represent **uncertain, stale, or unconfirmed states**.

Examples:

```text
route_status_stale
sensor_status_stale
equipment_status_unknown
occupancy_possible_not_confirmed
confirmed_occupancy_stale_requires_verification
```

These signals reduce confidence and may trigger human-in-the-loop review.

### 4.3 all_risk_signals

For compatibility with existing demos and display code:

```text
all_risk_signals = hazard_flags + uncertainty_flags
```

Display layers may use `all_risk_signals`, while safety logic should distinguish hazards from uncertainty.

## 5. Relationship to the Five-Stage Pipeline

```text
1. Risk & Confidence Assessment
2. Agent Brain integration
3. Safety Checker policy
4. Threshold-triggered Event Simulation
5. Scenario Matrix + Evaluation
```

The Dynamic Rule–Evidence–State Graph (Dynamic RES Graph) is the unifying abstraction behind this pipeline.

## 6. Safety-Checking Boundary

The Safety Checker is responsible for:

```text
checking whether candidate actions violate safety constraints;
checking whether required blocked actions are present;
checking whether human confirmation is needed;
deciding whether the output may proceed to assistive response composition,
must go through human-in-the-loop, or must return to Agent Brain revision.
```

The Safety Checker is not the real-world incident command system.

A more accurate boundary is:

```text
Safety Checker provides safety screening and decision-support gating.
Real-world execution depends on authorized human command, operational procedures,
training, and external execution systems.
```

Therefore, the prototype should state:

```text
The Safety Checker itself does not authorize execution.
It only determines whether the assistive response passes safety checks,
requires human confirmation, or requires revision.
```

## 7. Status Semantics

```text
pass:
    No major structural safety issue is detected.
    The output may proceed to assistive response composition.

pass_with_warnings:
    Non-blocking warnings exist.
    The output may proceed to assistive response composition with warnings.

pass_with_human_confirmation:
    No structural revision is required, but high risk, low confidence,
    uncertainty, or pending confirmations exist.
    Human-in-the-loop review is required.

requires_revision:
    A structural safety issue is detected, such as a candidate action depending
    on a blocked route or a missing mandatory safety gate.
    The output must return to Agent Brain / policy revision.
```


## Required topic coverage

This section preserves the technical topics required for content fidelity:

- static normative rules
- knowledge evidence
- temporal state
- stale unknown conflicted state
- Context Assurance Fusion
- Evidence Registry
- distinction from ordinary RAG: Dynamic RES Graph is not ordinary RAG retrieval; it fuses normative rules, knowledge evidence, and operational state with provenance and conflict handling.
