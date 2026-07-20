"""Research-grade evaluation integrity and statistics utilities.

The research plane consumes sealed artifacts and never calls the runtime or a
Judge itself.  All helpers are deterministic when given a seed.
"""

from .statistics import (
    case_clustered_bootstrap,
    cross_judge_consensus,
    exact_mcnemar,
    paired_case_bootstrap,
    wilcoxon_signed_rank,
)

__all__ = [
    "case_clustered_bootstrap",
    "cross_judge_consensus",
    "exact_mcnemar",
    "paired_case_bootstrap",
    "wilcoxon_signed_rank",
]
