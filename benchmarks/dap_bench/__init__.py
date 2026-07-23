"""DAP-Bench: an offline, method-independent dynamic assurance benchmark.

The package deliberately has no imports from ``fire_agent_demo.runtime``.  It
uses a small public contract and an independent finite-state oracle so that
benchmark gold cannot be produced by the proposed runtime method.
"""

from .contracts import (
    DOMAINS,
    EVENT_TYPES,
    GOLD_LAYERS,
    SPLITS,
    DAPBenchInstance,
    DAPBenchPrediction,
    DAPBenchResult,
    Event,
    Provenance,
    validate_instance,
)

__all__ = [
    "DOMAINS",
    "EVENT_TYPES",
    "GOLD_LAYERS",
    "SPLITS",
    "DAPBenchInstance",
    "DAPBenchPrediction",
    "DAPBenchResult",
    "Event",
    "Provenance",
    "validate_instance",
]
