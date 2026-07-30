"""Reference projection from feature/open-product states to the public contract."""

from __future__ import annotations

from dataclasses import fields

from ..open_product.model import OpenProductState, OpenProductTransition
from .observation_projection import (
    PublicCertificateSignature,
    PublicObservationSignature,
    PublicTransitionSignature,
    requested_ports,
)


def project_reference_state(state: OpenProductState) -> PublicObservationSignature:
    values = tuple(
        sorted(
            (item.name, getattr(state.certificate_class, item.name))
            for item in fields(state.certificate_class)
        )
    )
    resource_ports = tuple(
        (item.resource_id, item.kind.value, item.generation, item.available)
        for item in state.resource_state
    )
    return PublicObservationSignature(
        context_id=state.context_state.context_id,
        control_state=state.context_state.control_state,
        resource_ports=resource_ports,
        certificate=PublicCertificateSignature(values),
    )


def project_reference_transition(edge: OpenProductTransition) -> PublicTransitionSignature:
    return PublicTransitionSignature(
        source=project_reference_state(edge.source),
        target=project_reference_state(edge.target),
        edge_key=edge.edge_key,
        requested_ports=requested_ports(edge.payload),
    )


__all__ = ["project_reference_state", "project_reference_transition"]
