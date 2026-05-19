"""Phase 1 verification demo using a SYNTHETIC SPX-like options chain.

This proves the compute + presentation layers work end-to-end without
needing yfinance. The chain is hand-crafted to mimic the realistic
shape of SPX options open interest at a moment in time.

For real-data runs, use `run_eod.py --ticker SPY` on your local machine.
"""
from __future__ import annotations

import logging
import sys
from datetime import date, datetime, timezone, timedelta
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))

from src.config import DEFAULT_CONFIG
from src.ingestion.chain import OptionContract, OptionsChain
from src.compute import compute_gex_profile
from src.presentation import render_dashboard

logging.basicConfig(level=logging.INFO,
                    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
                    datefmt="%H:%M:%S")
log = logging.getLogger("demo")


def build_synthetic_spx_chain(spot: float = 7376.81) -> OptionsChain:
    """Build a synthetic SPX-like options chain that mimics realistic patterns:
    - Heavy put OI clustered just below spot (institutional hedges)
    - Heavy call OI clustered just above spot (retail bullish bets)
    - Open interest decaying with distance from spot
    - Multiple expirations: 0DTE, weekly, monthly
    - Realistic IV smile (higher IV on wings)
    """
    today = date.today()
    expirations = [
        today + timedelta(days=1),    # ~0DTE
        today + timedelta(days=7),    # weekly
        today + timedelta(days=30),   # monthly
        today + timedelta(days=60),   # next monthly
    ]
    expiry_weights = [0.45, 0.30, 0.18, 0.07]  # OI distribution across expiries

    # Strike grid: every 5 points around spot
    strike_lo = int(spot * 0.85 / 5) * 5
    strike_hi = int(spot * 1.15 / 5) * 5
    strikes = np.arange(strike_lo, strike_hi + 5, 5).tolist()

    contracts: list[OptionContract] = []
    rng = np.random.default_rng(42)

    for strike in strikes:
        # Distance from spot in standard deviations (~5% vol over week ~ 1 stdev SPX)
        moneyness = (strike - spot) / spot

        # IV smile: higher IV at wings
        base_iv = 0.18 + 0.6 * (moneyness ** 2) + rng.normal(0, 0.01)
        base_iv = max(0.08, min(base_iv, 1.0))

        # OI shape: heavy puts below, heavy calls above, with concentration zones
        # Put OI: heavy 2-5% below spot
        put_concentration = np.exp(-((moneyness + 0.03) ** 2) / (2 * 0.025 ** 2))
        # Call OI: heavy 1-3% above spot
        call_concentration = np.exp(-((moneyness - 0.02) ** 2) / (2 * 0.020 ** 2))

        for expiry, weight in zip(expirations, expiry_weights):
            # Call OI
            call_oi = int(
                15000 * call_concentration * weight
                * (1 + rng.normal(0, 0.15))
            )
            call_oi = max(0, call_oi)
            if call_oi > 0:
                contracts.append(OptionContract(
                    strike=float(strike),
                    expiry=expiry,
                    option_type="call",
                    open_interest=call_oi,
                    implied_volatility=base_iv * (1 + rng.normal(0, 0.05)),
                    bid=1.0, ask=1.1, last_price=1.05, volume=int(call_oi * 0.1),
                ))

            # Put OI
            put_oi = int(
                18000 * put_concentration * weight
                * (1 + rng.normal(0, 0.15))
            )
            put_oi = max(0, put_oi)
            if put_oi > 0:
                contracts.append(OptionContract(
                    strike=float(strike),
                    expiry=expiry,
                    option_type="put",
                    open_interest=put_oi,
                    implied_volatility=base_iv * (1 + rng.normal(0, 0.05)),
                    bid=1.0, ask=1.1, last_price=1.05, volume=int(put_oi * 0.1),
                ))

    return OptionsChain(
        ticker="^SPX-SYNTH",
        spot_price=spot,
        snapshot_time=datetime.now(timezone.utc),
        contracts=contracts,
    )


def main():
    log.info("Building synthetic SPX-like chain (spot=7376.81)...")
    chain = build_synthetic_spx_chain(spot=7376.81)
    log.info("Synthetic chain: %d contracts, %d expirations",
             chain.num_contracts, len(chain.expirations))

    log.info("Computing GEX profile...")
    profile = compute_gex_profile(
        chain,
        risk_free_rate=DEFAULT_CONFIG.risk_free_rate,
        dividend_yield=DEFAULT_CONFIG.dividend_yield,
        contract_multiplier=DEFAULT_CONFIG.contract_multiplier,
        iv_min=DEFAULT_CONFIG.iv_min,
        iv_max=DEFAULT_CONFIG.iv_max,
        strike_window_pct=0.08,  # ±8% window for the "near" view
    )

    log.info("=" * 60)
    log.info("GEX PROFILE — synthetic SPX-like data")
    log.info("=" * 60)
    log.info("Spot:           $%s", f"{profile.spot_price:,.2f}")
    log.info("Net GEX:        %s",  _fmt(profile.net_gex))
    log.info("Call GEX:       %s   (%s OI)",  _fmt(profile.call_gex), f"{profile.call_oi:,}")
    log.info("Put GEX:        %s   (%s OI)",  _fmt(profile.put_gex), f"{profile.put_oi:,}")
    log.info("Total |GEX|:    %s",  _fmt(profile.total_gex_abs))
    log.info("Call/Put Ratio: %s",  f"{profile.call_put_ratio:.3f}" if profile.call_put_ratio else "n/a")
    log.info("Call Wall:      %s",  f"${profile.call_wall:,.2f}" if profile.call_wall else "n/a")
    log.info("Put Wall:       %s",  f"${profile.put_wall:,.2f}" if profile.put_wall else "n/a")
    log.info("Zero Gamma:     %s",  f"${profile.zero_gamma:,.2f}" if profile.zero_gamma else "n/a")

    out_path = DEFAULT_CONFIG.output_dir / "SPX_synthetic_gex.png"
    render_dashboard(profile, out_path, zoom="near", near_window_pct=0.05)
    log.info("Dashboard saved -> %s", out_path)

    return out_path


def _fmt(v):
    s = "-" if v < 0 else ""
    a = abs(v)
    if a >= 1e9: return f"{s}${a/1e9:.2f}B"
    if a >= 1e6: return f"{s}${a/1e6:.2f}M"
    if a >= 1e3: return f"{s}${a/1e3:.2f}K"
    return f"{s}${a:.2f}"


if __name__ == "__main__":
    main()
