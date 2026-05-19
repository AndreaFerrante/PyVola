"""Dealer-positioning convention.

The standard heuristic (SqueezeMetrics/SpotGamma) assumes:
    - Customers BUY calls -> dealers are SHORT calls -> dealer call gamma is NEGATIVE
    - Customers BUY puts -> dealers are SHORT puts -> dealer put gamma is NEGATIVE

But by another widely-used convention (which produces the canonical
"short gamma below / long gamma above" curve), the signing is:
    - calls -> +GEX
    - puts  -> -GEX

This convention reflects the empirical observation that bullish positioning
in calls tends to suppress upside vol (dealers hedge against), while bearish
positioning in puts amplifies downside vol.

This is a heuristic and breaks down on specific days. We isolate it here
as a swappable function so we can experiment with alternatives:
    - signed-volume models (try to infer trade direction)
    - skew-adjusted models
    - asymmetric models that differ by moneyness
"""
from __future__ import annotations

from typing import Literal

import numpy as np

OptionType = Literal["call", "put"]


def standard_dealer_sign(option_type: OptionType) -> int:
    """Standard convention: calls +1, puts -1."""
    return 1 if option_type == "call" else -1


def sign_dealer_gamma(
    dollar_gamma: float | np.ndarray,
    option_type: OptionType,
) -> float | np.ndarray:
    """Apply dealer-convention sign to per-contract dollar gamma."""
    return dollar_gamma * standard_dealer_sign(option_type)
