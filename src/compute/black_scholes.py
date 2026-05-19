"""Black-Scholes gamma — pure mathematical functions.

These functions take pure numerical inputs and produce pure numerical outputs.
No I/O, no logging, no dependencies on data sources or storage.
This makes them trivially unit-testable.

Reference: Hull, "Options, Futures, and Other Derivatives", chapter on Greeks.
"""
from __future__ import annotations

import numpy as np
from scipy.stats import norm


def black_scholes_gamma(
    spot: float | np.ndarray,
    strike: float | np.ndarray,
    time_to_expiry: float | np.ndarray,
    volatility: float | np.ndarray,
    risk_free_rate: float = 0.045,
    dividend_yield: float = 0.0,
) -> float | np.ndarray:
    """Compute Black-Scholes gamma for European options.

    Gamma is identical for calls and puts under Black-Scholes
    (put-call parity preserves second derivatives).

    Args:
        spot: underlying price S
        strike: strike K
        time_to_expiry: T in years (e.g. 7 days = 7/365)
        volatility: annualized implied volatility (e.g. 0.20 for 20%)
        risk_free_rate: r, annualized continuous compounding
        dividend_yield: q, annualized continuous compounding

    Returns:
        Gamma value(s). Vectorized over numpy arrays.

    Notes:
        Gamma formula:
            gamma = (exp(-q*T) * phi(d1)) / (S * sigma * sqrt(T))
        where:
            d1 = (ln(S/K) + (r - q + sigma^2/2) * T) / (sigma * sqrt(T))
            phi = standard normal PDF
    """
    spot = np.asarray(spot, dtype=float)
    strike = np.asarray(strike, dtype=float)
    time_to_expiry = np.asarray(time_to_expiry, dtype=float)
    volatility = np.asarray(volatility, dtype=float)

    # Guard against numerical issues
    with np.errstate(divide="ignore", invalid="ignore"):
        sqrt_t = np.sqrt(time_to_expiry)
        sigma_sqrt_t = volatility * sqrt_t

        d1 = (
            np.log(spot / strike)
            + (risk_free_rate - dividend_yield + 0.5 * volatility ** 2) * time_to_expiry
        ) / sigma_sqrt_t

        gamma = (np.exp(-dividend_yield * time_to_expiry) * norm.pdf(d1)) / (
            spot * sigma_sqrt_t
        )

    # Replace any nan/inf from zero-T or zero-vol with 0 (expired or invalid)
    gamma = np.where(np.isfinite(gamma), gamma, 0.0)

    return gamma if gamma.ndim > 0 else float(gamma)


def dollar_gamma_per_contract(
    gamma: float | np.ndarray,
    spot: float | np.ndarray,
    contract_multiplier: int = 100,
) -> float | np.ndarray:
    """Convert raw gamma to dollar gamma per 1% move per contract.

    Dollar gamma represents the dollar change in delta hedge required
    for a 1% move in the underlying, for one contract.

    Formula: gamma * spot^2 * 0.01 * contract_multiplier

    The 0.01 scales from "per $1" to "per 1%".
    The contract_multiplier (100) converts per-share to per-contract.
    """
    return gamma * (spot ** 2) * 0.01 * contract_multiplier
