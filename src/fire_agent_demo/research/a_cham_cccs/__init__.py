"""Reference semantics for context-closed certified continuation separators.

This package is offline research code.  Importing it does not register runtime
hooks, obtain release authority, perform persistence, or access a network.
"""

from .certificate.features import (
    CertificateFeatureClass,
    CertificateFeatureProgram,
    extract_certificate_features,
)
from .context.compiler import compile_context
from .open_product.transitions import build_open_product
from .oracle.differential import compare_reference_to_oracle

CENTRAL_ALGORITHM = "Context-Fibred Open-Product Quotient Synthesis"
OPEN_SEMANTICS = "U_S = A_S^ctx || C_S^beta"

__all__ = [
    "CENTRAL_ALGORITHM",
    "OPEN_SEMANTICS",
    "CertificateFeatureClass",
    "CertificateFeatureProgram",
    "build_open_product",
    "compare_reference_to_oracle",
    "compile_context",
    "extract_certificate_features",
]

