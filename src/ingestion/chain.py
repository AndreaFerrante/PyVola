"""Normalized data structures for options chains.

These are source-agnostic. The ingestion layer's job is to convert
whatever raw format a data provider gives us (yfinance, IBKR, CBOE files)
into these structures. Downstream layers only see these.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Literal

import pandas as pd


OptionType = Literal["call", "put"]


@dataclass(frozen=True)
class OptionContract:
    """A single option contract snapshot."""
    strike: float
    expiry: date
    option_type: OptionType
    open_interest: int
    implied_volatility: float
    bid: float
    ask: float
    last_price: float
    volume: int


@dataclass
class OptionsChain:
    """Full options chain snapshot for an underlying at a moment in time."""
    ticker: str
    spot_price: float
    snapshot_time: datetime  # UTC
    contracts: list[OptionContract] = field(default_factory=list)

    def to_dataframe(self) -> pd.DataFrame:
        """Convert to a pandas DataFrame for downstream computation."""
        if not self.contracts:
            return pd.DataFrame(
                columns=[
                    "strike", "expiry", "option_type", "open_interest",
                    "implied_volatility", "bid", "ask", "last_price", "volume",
                ]
            )
        rows = [
            {
                "strike": c.strike,
                "expiry": c.expiry,
                "option_type": c.option_type,
                "open_interest": c.open_interest,
                "implied_volatility": c.implied_volatility,
                "bid": c.bid,
                "ask": c.ask,
                "last_price": c.last_price,
                "volume": c.volume,
            }
            for c in self.contracts
        ]
        return pd.DataFrame(rows)

    @property
    def num_contracts(self) -> int:
        return len(self.contracts)

    @property
    def expirations(self) -> list[date]:
        return sorted({c.expiry for c in self.contracts})
