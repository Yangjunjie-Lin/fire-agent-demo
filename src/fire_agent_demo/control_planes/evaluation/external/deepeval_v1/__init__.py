"""Black-box DeepEval External Evaluation v1.

This package reads completed benchmark cases and prediction artifacts. It does
not import or execute the FireAgent runtime pipeline.
"""

from .constants import PROTOCOL, PREDICTION_SCHEMA_VERSION

__all__ = ["PROTOCOL", "PREDICTION_SCHEMA_VERSION"]
