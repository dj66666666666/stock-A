# Architecture

## Scope

This project is a small and stable A-share short-term / intraday opportunity discovery system.
It is not a full quant platform, not a broker execution system, and not a heavy research stack.

The current stage goal is:

- stable local runs
- explainable candidate ranking
- practical report output for intraday research and post-market review
- minimal switching preparation for future real akshare data access

## Module Boundaries

### data_agent

Responsibilities:

- fetch
- clean
- validate
- store

Rules:

- only trusted input can enter scoring
- bad data cannot pass silently
- output must carry source metadata
- no trading logic lives here

### quant_agent

Responsibilities:

- score
- rank
- risk filter
- valuation filter
- minimal backtest prototype

Rules:

- read only processed data
- keep the fixed weighting structure
- keep outputs explainable
- avoid future leakage

### manager

Responsibilities:

- orchestrate `data_agent -> quant_agent`
- block scoring on data-quality failure
- build reports
- persist run metadata

Rules:

- do not compute factors directly
- keep warnings and run artifacts traceable

## Data Source Switching

The project now supports a minimal CLI-level source override:

- `--source mock`
- `--source akshare`

Current behavior:

- default stays on `mock`
- `akshare` keeps the same minute-bar output contract as the mock source
- the adapter is intentionally minimal and prepared for future real endpoint replacement

This keeps the rest of the pipeline unchanged:

1. fetch raw rows
2. clean into schema
3. validate data quality
4. store processed bars
5. score and rank candidates
6. generate JSON and Markdown reports

## Report Layer

The report layer is now stable enough for daily research use and includes:

- candidate ranking tables
- factor ranking views
- divergence watchlists
- theme aggregation views
- de-duplicated main theme view
- main theme rotation summary
- intraday action cards
- detailed candidate blocks

These views are reporting outputs only and do not change the stock scoring chain.
