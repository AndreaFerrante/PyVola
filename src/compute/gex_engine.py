"""GEX engine: aggregates options chain into per-strike GEX,
identifies walls, and computes the gamma flip / zero-gamma point.

Pure functions: takes an OptionsChain, returns a GexProfile.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone

import numpy as np
import pandas as pd

from ..ingestion.chain import OptionsChain
from .black_scholes import black_scholes_gamma, dollar_gamma_per_contract
from .dealer_convention import standard_dealer_sign

logger = logging.getLogger(__name__)


@dataclass
class GexProfile:
    """Computed GEX profile for an underlying at a moment in time."""
    ticker: str
    spot_price: float
    snapshot_time: datetime  # UTC

    # Per-strike aggregated GEX
    # DataFrame with columns: strike, call_gex, put_gex, net_gex
    strike_profile: pd.DataFrame = field(default_factory=pd.DataFrame)

    # Top-line KPIs (all in dollar terms)
    net_gex: float = 0.0           # sum of all signed gamma
    call_gex: float = 0.0          # sum of call-only signed gamma
    put_gex: float = 0.0           # sum of put-only signed gamma
    total_gex_abs: float = 0.0     # sum of |gamma| - magnitude metric

    # Open interest tallies
    call_oi: int = 0
    put_oi: int = 0
    total_oi: int = 0

    # Key strikes
    call_wall: float | None = None     # strike with largest positive call gamma
    put_wall: float | None = None      # strike with largest negative put gamma (most-negative)
    zero_gamma: float | None = None    # interpolated cumulative-zero crossing
    call_put_ratio: float | None = None  # call_gex / |put_gex|


def compute_gex_profile(
    chain: OptionsChain,
    risk_free_rate: float = 0.045,
    dividend_yield: float = 0.013,
    contract_multiplier: int = 100,
    iv_min: float = 0.01,
    iv_max: float = 5.0,
    strike_window_pct: float | None = 0.20,
) -> GexProfile:
    """Compute the full GEX profile from a normalized OptionsChain.

    Args:
        chain: the input OptionsChain
        risk_free_rate, dividend_yield: BS parameters
        contract_multiplier: 100 for standard equity/index options
        iv_min, iv_max: filter pathological IVs
        strike_window_pct: only consider strikes within +/- this fraction of spot
            (None = keep all)

    Returns:
        Fully populated GexProfile.
    """
    df = chain.to_dataframe()

    if df.empty:
        logger.warning("Empty chain for %s", chain.ticker)
        return GexProfile(
            ticker=chain.ticker,
            spot_price=chain.spot_price,
            snapshot_time=chain.snapshot_time,
        )

    spot = chain.spot_price

    # --- 1. Filter ---
    df = _filter_chain(df, spot, iv_min, iv_max, strike_window_pct)
    if df.empty:
        logger.warning("All contracts filtered out for %s", chain.ticker)
        return GexProfile(
            ticker=chain.ticker,
            spot_price=spot,
            snapshot_time=chain.snapshot_time,
        )

    # --- 2. Compute time to expiry (in years) ---
    today = pd.Timestamp(chain.snapshot_time.date())
    df["expiry_ts"] = pd.to_datetime(df["expiry"])
    df["tte_years"] = (df["expiry_ts"] - today).dt.days.clip(lower=0) / 365.0
    # Same-day expiry: tiny but non-zero so gamma doesn't blow up
    df.loc[df["tte_years"] == 0, "tte_years"] = 0.5 / 365.0

    # --- 3. Compute Black-Scholes gamma ---
    df["gamma"] = black_scholes_gamma(
        spot=spot,
        strike=df["strike"].values,
        time_to_expiry=df["tte_years"].values,
        volatility=df["implied_volatility"].values,
        risk_free_rate=risk_free_rate,
        dividend_yield=dividend_yield,
    )

    # --- 4. Per-contract dollar gamma ---
    df["dollar_gamma_per_contract"] = dollar_gamma_per_contract(
        df["gamma"].values, spot, contract_multiplier
    )

    # --- 5. Scale by OI; apply dealer sign ---
    df["sign"] = df["option_type"].map(standard_dealer_sign)
    df["dealer_gex"] = (
        df["dollar_gamma_per_contract"]
        * df["open_interest"]
        * df["sign"]
    )

    # --- 6. Aggregate per strike ---
    strike_profile = _aggregate_per_strike(df)

    # --- 7. KPIs ---
    call_gex = float(df.loc[df["option_type"] == "call", "dealer_gex"].sum())
    put_gex = float(df.loc[df["option_type"] == "put", "dealer_gex"].sum())
    net_gex = call_gex + put_gex
    total_gex_abs = float(df["dealer_gex"].abs().sum())

    call_oi = int(df.loc[df["option_type"] == "call", "open_interest"].sum())
    put_oi = int(df.loc[df["option_type"] == "put", "open_interest"].sum())

    # --- 8. Walls ---
    call_wall = _find_call_wall(strike_profile)
    put_wall = _find_put_wall(strike_profile)

    # --- 9. Zero-gamma / flip point (gamma-neutral price) ---
    zero_gamma = _find_zero_gamma(
        strike_profile, df, spot,
        risk_free_rate=risk_free_rate,
        dividend_yield=dividend_yield,
        contract_multiplier=contract_multiplier,
    )

    # --- 10. Ratio ---
    call_put_ratio = (call_gex / abs(put_gex)) if put_gex != 0 else None

    return GexProfile(
        ticker=chain.ticker,
        spot_price=spot,
        snapshot_time=chain.snapshot_time,
        strike_profile=strike_profile,
        net_gex=net_gex,
        call_gex=call_gex,
        put_gex=put_gex,
        total_gex_abs=total_gex_abs,
        call_oi=call_oi,
        put_oi=put_oi,
        total_oi=call_oi + put_oi,
        call_wall=call_wall,
        put_wall=put_wall,
        zero_gamma=zero_gamma,
        call_put_ratio=call_put_ratio,
    )


def _filter_chain(
    df: pd.DataFrame,
    spot: float,
    iv_min: float,
    iv_max: float,
    strike_window_pct: float | None,
) -> pd.DataFrame:
    """Drop bad rows: zero/missing IV, zero OI, far-OTM if windowed."""
    df = df.copy()
    df = df[df["open_interest"] > 0]
    df = df[df["implied_volatility"].between(iv_min, iv_max)]
    if strike_window_pct is not None:
        lo = spot * (1.0 - strike_window_pct)
        hi = spot * (1.0 + strike_window_pct)
        df = df[df["strike"].between(lo, hi)]
    return df


def _aggregate_per_strike(df: pd.DataFrame) -> pd.DataFrame:
    """Sum signed dollar gamma per strike, separated by call/put."""
    calls = (
        df[df["option_type"] == "call"]
        .groupby("strike")["dealer_gex"].sum()
        .rename("call_gex")
    )
    puts = (
        df[df["option_type"] == "put"]
        .groupby("strike")["dealer_gex"].sum()
        .rename("put_gex")
    )
    profile = pd.concat([calls, puts], axis=1).fillna(0.0).reset_index()
    profile["net_gex"] = profile["call_gex"] + profile["put_gex"]
    profile = profile.sort_values("strike").reset_index(drop=True)
    return profile


def _find_call_wall(profile: pd.DataFrame) -> float | None:
    """Strike with the largest positive call gamma."""
    if profile.empty:
        return None
    positive_calls = profile[profile["call_gex"] > 0]
    if positive_calls.empty:
        return None
    idx = positive_calls["call_gex"].idxmax()
    return float(profile.loc[idx, "strike"])


def _find_put_wall(profile: pd.DataFrame) -> float | None:
    """Strike with the most negative put gamma (largest in magnitude)."""
    if profile.empty:
        return None
    negative_puts = profile[profile["put_gex"] < 0]
    if negative_puts.empty:
        return None
    idx = negative_puts["put_gex"].idxmin()  # most negative
    return float(profile.loc[idx, "strike"])


def _find_zero_gamma(profile: pd.DataFrame, df_signed: pd.DataFrame, spot: float,
                     risk_free_rate: float, dividend_yield: float,
                     contract_multiplier: int) -> float | None:
    """Find the gamma-neutral price (a.k.a. zero gamma / gamma flip).

    Definition (SpotGamma-style): the hypothetical spot price S* at which
    the entire dealer book would have net-zero GEX. This is *not* the
    strike where cumulative GEX crosses zero — it's where the book itself
    would flip if price moved there.

    Method: scan a range of hypothetical spots around current spot,
    recompute total signed GEX at each, find the spot where it crosses zero.
    """
    if df_signed.empty:
        return None

    # Search range: +/- 15% around current spot, 200 grid points
    search_lo = spot * 0.85
    search_hi = spot * 1.15
    scan_spots = np.linspace(search_lo, search_hi, 200)

    strikes = df_signed["strike"].values
    ttes = df_signed["tte_years"].values
    ivs = df_signed["implied_volatility"].values
    ois = df_signed["open_interest"].values
    signs = df_signed["sign"].values

    total_gex_at_spot = np.zeros(len(scan_spots))

    for i, hyp_spot in enumerate(scan_spots):
        # Recompute gamma at this hypothetical spot
        from .black_scholes import black_scholes_gamma, dollar_gamma_per_contract
        gammas = black_scholes_gamma(
            spot=hyp_spot,
            strike=strikes,
            time_to_expiry=ttes,
            volatility=ivs,
            risk_free_rate=risk_free_rate,
            dividend_yield=dividend_yield,
        )
        dollar_g = dollar_gamma_per_contract(gammas, hyp_spot, contract_multiplier)
        signed = dollar_g * ois * signs
        total_gex_at_spot[i] = signed.sum()

    # Find zero crossing in the curve
    sign_curve = np.sign(total_gex_at_spot)
    for i in range(1, len(sign_curve)):
        if sign_curve[i - 1] <= 0 and sign_curve[i] > 0:
            x0, x1 = scan_spots[i - 1], scan_spots[i]
            y0, y1 = total_gex_at_spot[i - 1], total_gex_at_spot[i]
            if y1 == y0:
                return float(x0)
            return float(x0 - y0 * (x1 - x0) / (y1 - y0))

    return None
