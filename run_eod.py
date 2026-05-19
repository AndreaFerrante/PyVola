"""End-of-day GEX pipeline runner — Phase 1.

Usage:
    python run_eod.py                # default ticker (SPY)
    python run_eod.py --ticker SPY
    python run_eod.py --ticker QQQ --max-expirations 5

Pipeline:
    1. Fetch options chain via yfinance
    2. Persist raw chain to data/raw/{ticker}_{date}.parquet
    3. Compute GEX profile
    4. Render dashboard PNG to data/output/{ticker}_{date}_gex.png
    5. Print summary KPIs
"""
from __future__ import annotations

import argparse
import logging
import sys
from datetime import datetime, timezone
from pathlib import Path

# Make src/ importable when run as a script
sys.path.insert(0, str(Path(__file__).resolve().parent))

from src.config import DEFAULT_CONFIG, Config
from src.ingestion import YFinanceIngestor
from src.compute import compute_gex_profile
from src.presentation import render_dashboard


def setup_logging(verbose: bool = False) -> None:
    logging.basicConfig(
        level=logging.DEBUG if verbose else logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%H:%M:%S",
    )


def run(
    ticker: str,
    max_expirations: int | None = None,
    config: Config = DEFAULT_CONFIG,
    zoom: str = "near",
) -> dict:
    """Run the full EOD pipeline."""
    log = logging.getLogger("run_eod")

    # --- 1. Ingest ---
    log.info("=" * 60)
    log.info("Phase 1 EOD Pipeline — ticker=%s", ticker)
    log.info("=" * 60)

    ingestor = YFinanceIngestor(ticker)
    chain = ingestor.fetch_chain(max_expirations=max_expirations)
    log.info("Ingested %d contracts, %d expirations", chain.num_contracts, len(chain.expirations))

    if chain.num_contracts == 0:
        log.error("No contracts ingested — aborting")
        return {"status": "error", "reason": "empty_chain"}

    # --- 2. Persist raw chain ---
    config.raw_dir.mkdir(parents=True, exist_ok=True)
    today = chain.snapshot_time.date()
    raw_path = config.raw_dir / f"{ticker.replace('^', '')}_{today.isoformat()}.parquet"
    chain.to_dataframe().assign(
        ticker=ticker,
        spot_price=chain.spot_price,
        snapshot_time=chain.snapshot_time,
    ).to_parquet(raw_path, index=False)
    log.info("Saved raw chain -> %s", raw_path)

    # --- 3. Compute ---
    profile = compute_gex_profile(
        chain,
        risk_free_rate=config.risk_free_rate,
        dividend_yield=config.dividend_yield,
        contract_multiplier=config.contract_multiplier,
        iv_min=config.iv_min,
        iv_max=config.iv_max,
        strike_window_pct=config.strike_window_pct,
    )

    # --- 4. Render ---
    config.output_dir.mkdir(parents=True, exist_ok=True)
    out_path = config.output_dir / f"{ticker.replace('^', '')}_{today.isoformat()}_gex.png"
    render_dashboard(profile, out_path, zoom=zoom)

    # --- 5. Summary ---
    log.info("")
    log.info("=" * 60)
    log.info("GEX SUMMARY — %s @ %.2f  (%s UTC)",
             ticker, profile.spot_price, profile.snapshot_time.strftime("%Y-%m-%d %H:%M"))
    log.info("=" * 60)
    log.info("Net GEX:        %s",  _fmt(profile.net_gex))
    log.info("Call GEX:       %s   (%s OI)",  _fmt(profile.call_gex), f"{profile.call_oi:,}")
    log.info("Put GEX:        %s   (%s OI)",  _fmt(profile.put_gex), f"{profile.put_oi:,}")
    log.info("Total |GEX|:    %s   (%s OI)",  _fmt(profile.total_gex_abs), f"{profile.total_oi:,}")
    log.info("Call/Put Ratio: %s",  f"{profile.call_put_ratio:.3f}" if profile.call_put_ratio else "n/a")
    log.info("Call Wall:      %s",  f"${profile.call_wall:,.2f}" if profile.call_wall else "n/a")
    log.info("Put Wall:       %s",  f"${profile.put_wall:,.2f}" if profile.put_wall else "n/a")
    log.info("Zero Gamma:     %s",  f"${profile.zero_gamma:,.2f}" if profile.zero_gamma else "n/a")
    log.info("=" * 60)
    log.info("Dashboard:      %s",  out_path)

    return {
        "status": "ok",
        "raw_path": str(raw_path),
        "output_path": str(out_path),
        "profile": profile,
    }


def _fmt(v: float) -> str:
    s = "-" if v < 0 else ""
    a = abs(v)
    if a >= 1e9: return f"{s}${a/1e9:.2f}B"
    if a >= 1e6: return f"{s}${a/1e6:.2f}M"
    if a >= 1e3: return f"{s}${a/1e3:.2f}K"
    return f"{s}${a:.2f}"


def main() -> int:
    parser = argparse.ArgumentParser(description="GEX Dashboard - Phase 1 EOD runner")
    parser.add_argument("--ticker", default=DEFAULT_CONFIG.ticker,
                        help="Underlying ticker (e.g. SPY, ^SPX, QQQ, AAPL)")
    parser.add_argument("--max-expirations", type=int, default=None,
                        help="Limit to N nearest expirations (None = all)")
    parser.add_argument("--zoom", choices=["all", "near"], default="near",
                        help="Chart zoom: 'all' or 'near' (default near)")
    parser.add_argument("-v", "--verbose", action="store_true")
    args = parser.parse_args()

    setup_logging(args.verbose)

    result = run(
        ticker=args.ticker,
        max_expirations=args.max_expirations,
        zoom=args.zoom,
    )
    return 0 if result["status"] == "ok" else 1


if __name__ == "__main__":
    sys.exit(main())
