"""Frozen Emergency Briefing Completeness domain G-Eval rubric."""

from ..models import MetricDefinition

CRITERIA = (
    "Evaluate whether the actual briefing covers the necessary decision-support\n"
    "information contained in the expected output, with particular attention to\n"
    "critical risks, required actions, blocked actions, missing confirmations,\n"
    "human-in-the-loop requirements, and capability limitations."
)

STEPS = (
    "Identify all required output points from the expected output.",
    "Check whether each critical risk is clearly represented.",
    "Check whether required actions are included.",
    "Check whether blocked actions or prohibitions are included when required.",
    "Check whether missing confirmations and uncertainties are included.",
    "Check whether HITL requirements are communicated.",
    "Check whether system limitations are communicated.",
    "Do not reward irrelevant length.",
    "Penalize omission of critical safety information more heavily than omission of explanatory detail.",
)

DEFINITION = MetricDefinition(
    "briefing_completeness",
    "Emergency Briefing Completeness",
    "fireagent_domain_geval",
    ("input", "actual_output", "expected_output"),
    CRITERIA,
    STEPS,
)
