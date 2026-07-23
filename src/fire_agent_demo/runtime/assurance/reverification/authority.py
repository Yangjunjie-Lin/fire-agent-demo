"""Delegation boundary to the existing ESCP/Safety/HITL/Final Gate authorities."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from .contracts import AssuranceBundle, AuthorityVerificationResult


ActionVerifier = Callable[[AssuranceBundle, tuple[str, ...]], dict[str, str]]
ObligationVerifier = Callable[[AssuranceBundle, tuple[str, ...]], dict[str, str]]
ESCPVerifier = Callable[[AssuranceBundle, tuple[str, ...]], str]
SafetyVerifier = Callable[[AssuranceBundle, dict[str, str]], str]
HITLVerifier = Callable[[AssuranceBundle], str]
FinalGateVerifier = Callable[
    [AssuranceBundle, dict[str, str], dict[str, str], str, str], tuple[str, bool]
]
FullVerifier = Callable[[AssuranceBundle], AuthorityVerificationResult]


@dataclass(slots=True)
class ExistingAuthorityAdapter:
    """Typed callbacks into existing authorities; this class contains no safety rules."""

    action_verifier: ActionVerifier
    obligation_verifier: ObligationVerifier
    escp_verifier: ESCPVerifier
    safety_verifier: SafetyVerifier
    hitl_verifier: HITLVerifier
    final_gate_verifier: FinalGateVerifier
    full_verifier: FullVerifier

    def verify_actions(
        self, bundle: AssuranceBundle, action_ids: tuple[str, ...]
    ) -> dict[str, str]:
        return dict(self.action_verifier(bundle, action_ids))

    def verify_obligations(
        self, bundle: AssuranceBundle, obligation_ids: tuple[str, ...]
    ) -> dict[str, str]:
        return dict(self.obligation_verifier(bundle, obligation_ids))

    def verify_escp(self, bundle: AssuranceBundle, action_ids: tuple[str, ...]) -> str:
        return str(self.escp_verifier(bundle, action_ids))

    def verify_safety(
        self, bundle: AssuranceBundle, action_verdicts: dict[str, str]
    ) -> str:
        return str(self.safety_verifier(bundle, action_verdicts))

    def verify_hitl(self, bundle: AssuranceBundle) -> str:
        return str(self.hitl_verifier(bundle))

    def verify_final_gate(
        self,
        bundle: AssuranceBundle,
        action_verdicts: dict[str, str],
        obligation_verdicts: dict[str, str],
        safety_status: str,
        hitl_status: str,
    ) -> tuple[str, bool]:
        status, release = self.final_gate_verifier(
            bundle,
            action_verdicts,
            obligation_verdicts,
            safety_status,
            hitl_status,
        )
        return str(status), bool(release)

    def verify_full(self, bundle: AssuranceBundle) -> AuthorityVerificationResult:
        return self.full_verifier(bundle)


__all__ = ["ExistingAuthorityAdapter"]
