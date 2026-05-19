"""Ingestion layer: data sources are isolated here."""
from .chain import OptionContract, OptionsChain
from .yfinance_ingestor import YFinanceIngestor

__all__ = ["OptionContract", "OptionsChain", "YFinanceIngestor"]
