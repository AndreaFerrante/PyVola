"""yfinance-based ingestor for Phase 1 prototyping.

Free, EOD-quality data. Good enough to validate the math.
In Phase 3 this gets replaced by an IBKR ingestor implementing the
same interface (returning an OptionsChain).
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone

import pandas as pd
import yfinance as yf

from .chain import OptionContract, OptionsChain

logger = logging.getLogger(__name__)


class YFinanceIngestor:
    """Fetches options chain via yfinance.

    Limitations of yfinance for options:
    - OI updates once per day after market close (EOD-only)
    - IV is calculated by yfinance, sometimes stale on deep OTM
    - SPX index ("^SPX") often has gaps; SPY is more reliable for prototyping
    - 15-minute delayed quotes
    """

    def __init__(self, ticker: str):
        self.ticker = ticker
        self._yf_ticker = yf.Ticker(ticker)

    def fetch_spot_price(self) -> float:
        """Fetch the current/last spot price for the underlying."""
        # Try multiple fields; yfinance has been inconsistent across versions.
        info = self._yf_ticker.fast_info
        for key in ("last_price", "lastPrice", "regularMarketPrice", "previousClose"):
            try:
                val = getattr(info, key, None) if not isinstance(info, dict) else info.get(key)
                if val is not None and val > 0:
                    return float(val)
            except (AttributeError, KeyError, TypeError):
                continue

        # Fallback: history
        hist = self._yf_ticker.history(period="1d")
        if not hist.empty:
            return float(hist["Close"].iloc[-1])

        raise RuntimeError(f"Could not fetch spot price for {self.ticker}")

    def fetch_chain(self, max_expirations: int | None = None) -> OptionsChain:
        """Fetch the full options chain across all available expirations.

        Args:
            max_expirations: if set, limit to the N nearest expirations
                (useful for prototyping/speed). None = all.
        """
        spot = self.fetch_spot_price()
        snapshot_time = datetime.now(timezone.utc)

        expirations = self._yf_ticker.options
        if not expirations:
            logger.warning("No expirations returned for %s", self.ticker)
            return OptionsChain(self.ticker, spot, snapshot_time, [])

        if max_expirations is not None:
            expirations = expirations[:max_expirations]

        contracts: list[OptionContract] = []

        for exp_str in expirations:
            try:
                exp_date = pd.to_datetime(exp_str).date()
                chain = self._yf_ticker.option_chain(exp_str)
            except Exception as e:
                logger.warning("Failed to fetch %s expiry %s: %s", self.ticker, exp_str, e)
                continue

            contracts.extend(self._df_to_contracts(chain.calls, exp_date, "call"))
            contracts.extend(self._df_to_contracts(chain.puts, exp_date, "put"))

        logger.info(
            "Fetched %d contracts for %s across %d expirations (spot=%.2f)",
            len(contracts), self.ticker, len(expirations), spot,
        )

        return OptionsChain(
            ticker=self.ticker,
            spot_price=spot,
            snapshot_time=snapshot_time,
            contracts=contracts,
        )

    @staticmethod
    def _df_to_contracts(
        df: pd.DataFrame, expiry, option_type
    ) -> list[OptionContract]:
        """Convert a yfinance options DataFrame slice into OptionContract objects."""
        if df is None or df.empty:
            return []

        contracts = []
        for _, row in df.iterrows():
            try:
                contracts.append(
                    OptionContract(
                        strike=float(row["strike"]),
                        expiry=expiry,
                        option_type=option_type,
                        open_interest=int(row.get("openInterest", 0) or 0),
                        implied_volatility=float(row.get("impliedVolatility", 0.0) or 0.0),
                        bid=float(row.get("bid", 0.0) or 0.0),
                        ask=float(row.get("ask", 0.0) or 0.0),
                        last_price=float(row.get("lastPrice", 0.0) or 0.0),
                        volume=int(row.get("volume", 0) or 0),
                    )
                )
            except (ValueError, TypeError) as e:
                logger.debug("Skipped malformed row: %s", e)
                continue
        return contracts
