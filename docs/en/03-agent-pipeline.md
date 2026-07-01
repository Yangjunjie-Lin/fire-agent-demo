# Agent / Runtime Pipeline

The online runtime pipeline is an assistive decision-support flow. It is not a real-world command system and does not authorize execution.

## Current Flow

```text
Scenario input
-> Structured incident
-> Rule matching
-> Evidence retrieval
-> Dynamic state query
-> Risk / Confidence Assessment
-> Agent Brain
-> Evidence Bundle / Citation Audit
-> Safety Checker
-> HITL
-> Constrained LLM Briefing
-> Output Safety Checker
-> Final Assistive Response
```

## Structured Incident

The parser extracts location, floor, area, fire type, smoke level, trapped-people signals, blocked-route signals, requested actions, and uncertainty indicators.

## Rule Matching And Evidence Retrieval

The pipeline matches 4A stable rules and retrieves 4B GraphRAG-ready evidence. Retrieved evidence can later be bound into action-level evidence bundles and citation audit results.

The LLM does not create evidence IDs, chunk IDs, rule IDs, or graph traces.

## Dynamic State Query

Dynamic State DB / Dynamic Tools provide demo-level route, sensor, equipment, resource, and occupancy state. State carries confidence and freshness metadata so stale, unknown, possible, confirmed, failed, or blocked conditions can affect risk and HITL behavior.

## Risk / Confidence Assessment

Risk / confidence assessment combines rule severity, dynamic hazards, evidence support, freshness, dynamic state confidence, and human confirmation readiness.

`confidence_score` means decision-readiness confidence, not only sensor confidence.

## Agent Brain

Agent Brain generates:

- candidate assistive actions
- blocked actions
- missing confirmations
- uncertainty notes
- safety rationale

It does not execute actions.

## Evidence Bundle / Citation Audit

Evidence bundle binds action-level output to source chunks, matched rules, and graph traces. Citation audit records coverage, missing evidence, and potential conflicts.

Missing or conflicting evidence should trigger conservative handling or human review.

## Safety Checker / HITL

Safety Checker screens for unsafe, unsupported, or over-authorized actions. HITL handles high-risk, low-confidence, stale, missing-evidence, conflicting-evidence, or confirmation-required cases.

Safety Checker does not authorize real-world execution.

## Constrained LLM Briefing

The optional LLM layer rewrites already gated structured results into a more readable briefing. It must not:

- add unsupported actions;
- create evidence IDs;
- override Safety Checker;
- bypass HITL;
- authorize real-world execution.

Output Safety Checker blocks LLM text that crosses the safety boundary. The deterministic final response remains available as fallback.

## Final Response

The final response is assistive only:

```text
real_world_execution_allowed=False
```
