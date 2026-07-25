"""Context-fibred open product and fixed-point reachability."""

from .model import OpenProduct, OpenProductState, OpenProductTransition
from .reachability import reachable_move_traces, universal_reachability
from .transitions import build_open_product

__all__ = [
    "OpenProduct",
    "OpenProductState",
    "OpenProductTransition",
    "build_open_product",
    "reachable_move_traces",
    "universal_reachability",
]

