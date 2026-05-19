# PyVola

PyVola is a **Gamma Exposure (GEX) dashboard** for US equity and index options. It fetches an options chain, computes per-strike dealer gamma exposure using Black-Scholes, and renders a SpotGamma-style chart with the key structural levels traders use to anticipate market dynamics.

## What It Does

Given a ticker (e.g. `SPY`, `QQQ`, `^SPX`), PyVola:

1. **Fetches** the full options chain across all expirations via yfinance (EOD data, free)
2. **Computes** Black-Scholes gamma for every contract, converts to dollar gamma per 1% spot move, applies the dealer-convention sign (calls `+`, puts `−`), and aggregates by strike
3. **Identifies** the key structural levels:
   - **Call Wall** — strike with the largest positive (call) gamma; acts as resistance
   - **Put Wall** — strike with the largest negative (put) gamma; acts as support
   - **Zero Gamma / Flip Point** — the price at which net dealer gamma crosses zero; below it dealers are short gamma (amplify moves), above it they are long gamma (dampen moves)
4. **Renders** a dark-theme PNG dashboard with green/red per-strike bars, a dashed spot-price line, highlighted walls, and a KPI panel showing Net GEX, Call GEX, Put GEX, Total |GEX|, Call/Put ratio, and all three key strikes

## Quick Start

```bash
pip install yfinance numpy scipy pandas matplotlib pyarrow

# Run on SPY (default)
python run_eod.py

# Run on a different ticker, limit to 5 nearest expirations
python run_eod.py --ticker QQQ --max-expirations 5
```

Output is saved to `data/output/{ticker}_{date}_gex.png`. The raw chain is cached to `data/raw/{ticker}_{date}.parquet`.

```bash
# Verify the math without a live network connection
python demo_synthetic.py
```

## Architecture

The codebase is organized into four strict layers — each layer only talks to the one below it:

```
src/
├── ingestion/      # Fetch & normalize raw chain data into OptionsChain / OptionContract
│   ├── chain.py              — source-agnostic data structures
│   └── yfinance_ingestor.py  — yfinance adapter (replaceable with IBKR, CBOE, etc.)
├── compute/        # Pure math — no I/O, fully unit-tested
│   ├── black_scholes.py      — vectorized BS gamma, dollar gamma per contract
│   ├── dealer_convention.py  — signing heuristic (swappable)
│   └── gex_engine.py         — aggregation, wall detection, zero-gamma scan → GexProfile
├── persistence/    # (Phase 2) Postgres storage; Phase 1 uses parquet files
└── presentation/   # matplotlib rendering → PNG
    └── dashboard.py
```

The ingestion adapter is the only piece that changes when you swap the data source. The compute and presentation layers never touch raw data.

## Key Concepts

| Term | Meaning |
|---|---|
| **Dollar Gamma** | `gamma × spot² × 0.01 × 100` — the dollar delta change per 1% spot move per contract |
| **Dealer GEX** | Dollar gamma × OI × sign (call `+1`, put `−1`) — proxy for how much hedging dealers must do |
| **Call Wall** | Strike with the peak positive GEX; dealers buy spot as price rises toward it, capping upside |
| **Put Wall** | Strike with the peak negative GEX; dealers sell spot as price falls toward it, amplifying downside |
| **Zero Gamma** | Price where total dealer gamma flips sign; below = volatile regime, above = suppressed/pinned regime |

## Configuration

Edit `src/config.py` or pass arguments to `run_eod.py`:

| Parameter | Default | Description |
|---|---|---|
| `ticker` | `SPY` | Underlying ticker |
| `risk_free_rate` | `0.045` | Annualized risk-free rate |
| `dividend_yield` | `0.013` | Annualized dividend yield |
| `iv_min` / `iv_max` | `0.01` / `5.0` | Filter out pathological implied volatilities |
| `strike_window_pct` | `0.20` | Keep only strikes within ±20% of spot |
| `contract_multiplier` | `100` | Standard equity/index multiplier |

## Tests

```bash
pytest tests/
```

`test_black_scholes.py` validates the gamma formula against known analytical values. `test_gex_engine.py` validates wall detection, zero-gamma identification, and aggregation logic.

## Limitations

- **EOD only** — yfinance OI updates once per day after market close; intraday GEX is not supported in Phase 1
- **IV quality** — yfinance IV can be stale on deep out-of-the-money strikes; the IV filter mitigates this
- **SPX index** — `^SPX` options coverage in yfinance is incomplete; `SPY` is the recommended proxy for prototyping
- **Dealer convention** — the call `+` / put `−` signing is a widely-used heuristic (SqueezeMetrics / SpotGamma convention), not an exact model of actual dealer positioning

## License

See [LICENSE](LICENSE).

---

> **Note:** This is a Phase 1 prototype focused on validating the math and visualization pipeline. Phase 2 will add a Postgres persistence layer and intraday data support via IBKR.
