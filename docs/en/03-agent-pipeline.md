# Agent Pipeline

## Components

```text
Scenario Parser
  -> Behavior pipeline
  -> Agent Brain
  -> Response Composer
  -> Safety Checker
  -> Human-in-the-loop
  -> Final Response Composer
```

## Scenario Parser

The parser extracts structured incident facts such as building, floor, area, fire type, smoke level, trapped people, blocked exits, and requested actions.

## Behavior Pipeline

The behavior pipeline combines:

- Query Router
- Risk Assessor
- 4A stable rule matcher
- 4B evidence retriever
- 4C dynamic tool runner

It produces structured context for downstream agent reasoning.

## Agent Brain

Agent Brain turns retrieved evidence and dynamic state into:

- candidate assistive actions
- prohibited actions
- required safety constraints
- human confirmation tasks
- uncertainty and stale-data warnings

## Response Composer

Response Composer organizes the intermediate agent output into a commander-facing briefing before final safety gates are applied.

## Safety Checker

Safety Checker validates candidate actions against hard safety boundaries, including blocked routes, electrical fire constraints, stale dynamic state, trapped occupants, and missing protective-condition checks.

## Human-in-the-loop

Human-in-the-loop controls whether final response generation is allowed. High-risk scenarios can remain blocked until required confirmations are supplied.

Important statuses:

```text
awaiting_human_confirmation
human_confirmed
rejected_or_needs_revision
```

## Final Response Composer

Final Response Composer generates the final assistive response only when safety and human gates allow it.

Important final states:

```text
final_assistive_response_ready
blocked_by_human_review
blocked_by_safety_checker
```

Even when the final response is ready:

```text
real_world_execution_allowed: False
```
