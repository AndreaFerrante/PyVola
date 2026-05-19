"""Configuration for the GEX dashboard.

All tunable parameters live here. Ticker is parameterized from day one
to support SPX, SPY, NDX, QQQ, and individual names without code changes.
"""
from dataclasses import dataclass, field
from pathlib import Path


@dataclass(frozen=True)
class Config:
    # --- Instrument ---
    # yfinance ticker for the underlying.
    # Note: SPX index options chain on yfinance is best accessed via "^SPX"
    # but yfinance options coverage for indices is limited;
    # for Phase 1 prototyping, SPY is a reliable proxy.
    ticker: str = "SPY"

    # Contract multiplier (100 for standard equity/index options)
    contract_multiplier: int = 100

    # Risk-free rate (annualized). Small impact on gamma; constant is fine for Phase 1.
    risk_free_rate: float = 0.045

    # Dividend yield (annualized). Approximation for SPX/SPY.
    dividend_yield: float = 0.013

    # --- IV filtering (avoid pathological deep-OTM data) ---
    iv_min: float = 0.01
    iv_max: float = 5.0

    # --- Strike filtering (focus on relevant strikes) ---
    # Keep strikes within +/- this fraction of spot price.
    # Set to None to keep all strikes.
    strike_window_pct: float = 0.20  # ±20% of spot

    # --- Paths ---
    project_root: Path = field(default_factory=lambda: Path(__file__).resolve().parent.parent.parent)

    @property
    def data_dir(self) -> Path:
        return self.project_root / "data"

    @property
    def raw_dir(self) -> Path:
        return self.data_dir / "raw"

    @property
    def output_dir(self) -> Path:
        return self.data_dir / "output"


DEFAULT_CONFIG = Config()
