"""Canonical online FireAgent runtime.

Public execution APIs live in :mod:`fire_agent_demo.runtime.pipeline`.  The
root package deliberately performs no eager imports so low-level contracts can
be imported without initializing the pipeline.
"""

__all__: list[str] = []
