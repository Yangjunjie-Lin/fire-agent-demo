"""Deprecated output dispatch preserving the historical Final Gate v2 call."""

from __future__ import annotations

from typing import Any

from fire_agent_demo.compatibility.final_gate_v2 import apply_final_gate_v2


def apply_final_gate(**kwargs: Any) -> dict[str, Any]:
    """Dispatch legacy v2 payloads; canonical Proof-Carrying Output Assurance payloads use the runtime API."""

    briefing = kwargs.get("briefing")
    if (
        isinstance(briefing, dict)
        and briefing.get("schema_version") == "structured-briefing-v2"
    ):
        from fire_agent_demo.runtime.stages.output.final_gate.service import (
            apply_final_gate as apply_final_gate_v3,
        )

        return apply_final_gate_v3(**kwargs)
    return apply_final_gate_v2(**kwargs)


__all__ = ["apply_final_gate"]
