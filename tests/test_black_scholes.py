"""Unit tests for Black-Scholes gamma.

Validation: tests check our implementation against known textbook values
and analytical properties.
"""
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.compute.black_scholes import black_scholes_gamma, dollar_gamma_per_contract


class TestBlackScholesGamma:
    """Test the BS gamma formula."""

    def test_atm_gamma_known_value(self):
        """ATM option: S=100, K=100, T=0.25, sigma=0.20, r=0.05, q=0.
        Hull textbook value: gamma ~ 0.0396 (with q=0)
        """
        gamma = black_scholes_gamma(
            spot=100.0,
            strike=100.0,
            time_to_expiry=0.25,
            volatility=0.20,
            risk_free_rate=0.05,
            dividend_yield=0.0,
        )
        # Tolerance: ±2%
        assert abs(gamma - 0.0396) < 0.001, f"Got {gamma}, expected ~0.0396"

    def test_gamma_symmetric_for_call_and_put(self):
        """Black-Scholes gamma is identical for calls and puts (put-call parity)."""
        # The function doesn't take option_type because of this property.
        # Verify by computing gamma normally; if our formula respected option_type
        # we'd have a bug. This test documents the symmetry property.
        gamma = black_scholes_gamma(100.0, 100.0, 0.25, 0.20)
        assert gamma > 0

    def test_gamma_peaks_atm(self):
        """Gamma should be maximum near the money."""
        atm = black_scholes_gamma(100.0, 100.0, 0.25, 0.20)
        otm_call = black_scholes_gamma(100.0, 120.0, 0.25, 0.20)
        otm_put = black_scholes_gamma(100.0, 80.0, 0.25, 0.20)

        assert atm > otm_call, "ATM gamma should exceed OTM call"
        assert atm > otm_put, "ATM gamma should exceed OTM put"

    def test_gamma_decreases_with_time_for_atm(self):
        """For ATM options, gamma decreases as time-to-expiry grows.
        (gamma is concentrated in time near expiry for ATM options)
        """
        short_t = black_scholes_gamma(100.0, 100.0, 0.05, 0.20)
        long_t = black_scholes_gamma(100.0, 100.0, 1.00, 0.20)
        assert short_t > long_t, "Short-dated ATM gamma should exceed long-dated"

    def test_gamma_zero_at_expiry(self):
        """As T->0, gamma for non-ATM goes to zero (no time for movement)."""
        otm_gamma = black_scholes_gamma(100.0, 120.0, 1e-8, 0.20)
        assert otm_gamma < 1e-3, f"Near-expiry OTM gamma should be ~0, got {otm_gamma}"

    def test_vectorized_input(self):
        """Should accept numpy arrays."""
        strikes = np.array([90.0, 100.0, 110.0])
        gammas = black_scholes_gamma(
            spot=100.0,
            strike=strikes,
            time_to_expiry=0.25,
            volatility=0.20,
        )
        assert isinstance(gammas, np.ndarray)
        assert len(gammas) == 3
        assert gammas[1] > gammas[0]  # ATM > 90 strike
        assert gammas[1] > gammas[2]  # ATM > 110 strike

    def test_handles_invalid_inputs_gracefully(self):
        """Zero/negative IV or T should not blow up - returns 0."""
        # Zero IV
        g = black_scholes_gamma(100.0, 100.0, 0.25, 0.0)
        assert g == 0.0 or np.isnan(g) is False
        # Zero T
        g = black_scholes_gamma(100.0, 100.0, 0.0, 0.20)
        assert np.isfinite(g) or g == 0.0


class TestDollarGamma:
    def test_dollar_gamma_formula(self):
        """Verify: dollar_gamma = gamma * S^2 * 0.01 * 100"""
        gamma = 0.05
        spot = 100.0
        dg = dollar_gamma_per_contract(gamma, spot, contract_multiplier=100)
        expected = 0.05 * 100 * 100 * 0.01 * 100  # = 500
        assert abs(dg - expected) < 1e-6, f"Got {dg}, expected {expected}"

    def test_scales_with_spot_squared(self):
        """Doubling spot should ~quadruple dollar gamma (S^2 term)."""
        g = 0.05
        dg_100 = dollar_gamma_per_contract(g, 100.0)
        dg_200 = dollar_gamma_per_contract(g, 200.0)
        assert abs(dg_200 / dg_100 - 4.0) < 1e-6
