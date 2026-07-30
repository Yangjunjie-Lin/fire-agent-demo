"""Method-independent formal instance generation."""

from .contracts import GENERATOR_VERSION, GeneratorConfig
from .formal import FormalGenerator, regenerate_instance
from .oracle import compute_gold, oracle_consistency_errors

__all__ = [
    "GENERATOR_VERSION",
    "GeneratorConfig",
    "FormalGenerator",
    "compute_gold",
    "oracle_consistency_errors",
    "regenerate_instance",
]
