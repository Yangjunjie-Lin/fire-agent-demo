"""A-CHAM v13 Proof-Commitment Frontier representation foundation."""

# ruff: noqa: F401,F403

from .adapters import (
    AdapterMappingResult,
    adapt_a_cham_context_to_release_contract,
    adapt_assurance_certificates_to_commitments,
    adapt_current_actah_to_full_history,
    adapt_plan_version_to_residual_plan,
)
from .canonical import (
    ProofCommitmentFrontier,
    canonical_pcf_hash,
    canonicalize_pcf,
)
from .commitments import CommitmentDependency, ProofCommitment
from .contracts import *  # noqa: F403
from .enums import *  # noqa: F403
from .errors import *  # noqa: F403
from .history import FullCertificationHistory
from .lifecycle import ALLOWED_TRANSITIONS, can_transition, transition_commitment
from .service import PCFService, compile_explicit_pcf
from .shadow import PCFShadowSnapshot, build_pcf_shadow_snapshot


__all__ = [name for name in globals() if not name.startswith("_")]
