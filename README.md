# A-Share Intraday Discovery System

This project is a small, stable, and explainable A-share short-term / intraday opportunity discovery system.
It is built for practical ranking and report generation, not for full-platform quant infrastructure.

## Project Goal

The current stage focuses on:

- fast local mock runs
- explainable candidate scoring and ranking
- theme and mainline aggregation for research
- report output suitable for intraday study and post-market review
- minimal preparation for future akshare data switching

## Module Boundaries

- `data_agent`: fetch, clean, validate, and store trusted input only
- `quant_agent`: score, rank, filter, and run the minimal backtest prototype
- `manager`: orchestrate the pipeline, block on data-quality failure, and generate reports

## Explicitly Out Of Scope

- broker execution
- LOF strategy or LOF agent
- heavy GUI
- complex NLP platform
- large institutional backtest engine
- heavy real-data crawling system

## Installation

Python 3.11+ is recommended.

```bash
pip install -r requirements.txt
```

or

```bash
pip install -e .
```

## Local Run

Initialize runtime directories:

```bash
python -m a_share_intraday_system.main init
```

Run only the data pipeline:

```bash
python -m a_share_intraday_system.main fetch-data
```

Run the full pipeline with the default mock source:

```bash
python -m a_share_intraday_system.main score
```

Render the latest report:

```bash
python -m a_share_intraday_system.main report
```

Run repeated real-source acceptance checks:

```bash
python -m a_share_intraday_system.main --source akshare source-acceptance --runs 3
python -m a_share_intraday_system.main --source akshare source-acceptance --runs 5 --compare-source tushare
python -m a_share_intraday_system.main --source baostock source-acceptance --runs 5 --trade-date 2025-04-18 --bar-frequency 5
```

## CLI Source Switching

The CLI now supports a minimal source switch:

```bash
python -m a_share_intraday_system.main --source mock score
python -m a_share_intraday_system.main --source akshare fetch-data
python -m a_share_intraday_system.main --source akshare score
```

Current behavior:

- `mock` remains the default and recommended stable path
- `akshare` is a minimal compatibility entry only
- the rest of the pipeline stays unchanged because the adapter follows the same minute-bar schema contract
- `source-acceptance` is the recommended next step for validating real-source stability before deeper strategy iteration

## Scoring Philosophy

The fixed stage-version weights are:

- `intraday_strength`: 50%
- `chip_structure`: 30%
- `sentiment`: 15%
- `valuation_risk`: 5%

Interpretation:

- intraday strength and chip structure are the core
- sentiment is only a support layer
- valuation and financial risk are only light penalties / filters

## Report Highlights

The report currently includes:

- Top Candidates
- Research Views
- Divergence Watchlist
- Sector / Theme Research Views
- Main Theme Research View
- Main Theme Rotation Summary
- Intraday Action Cards
- Multi-Theme Overlap Watchlist
- Detailed Candidate Blocks

JSON output keeps the structured fields for future programmatic use.
Markdown output is optimized for human scanning.

## Real-Source Acceptance

For real-data validation, use `source-acceptance` instead of jumping straight into factor tuning.
It is designed to answer:

- how often fallback is triggered
- which symbols more often show gap issues
- whether the selected source changes during repeated runs
- how the primary source and one backup source differ in bar counts

The acceptance summary stays at the data-quality and source-routing layer.
It does not change the stock scoring chain.

For the current free-source setup, the most practical stability path is:

- use `baostock` for historical `5` minute acceptance checks
- use `akshare` as an experimental real-time probe only
- compare repeated runs on one fixed `trade_date` before trusting the route in regular research

Recommended stable baseline command:

```bash
python -m a_share_intraday_system.main --source baostock source-acceptance --runs 5 --trade-date 2025-04-18 --bar-frequency 5
```

This `baostock 5m historical acceptance` path has now been validated as the current repeatable free-source baseline.

## Docs

Useful docs:

- [Architecture](./docs/architecture.md)
- [Scoring Model](./docs/scoring_model.md)
- [Report Usage Guide](./docs/report_usage.md)

## Next Extension Path

- replace the minimal akshare placeholder with real normalized endpoints
- enrich metadata adapters while keeping schema compatibility
- strengthen data-quality checks before enabling wider real-data use
- continue iterative refinement without changing the core scoring chain unnecessarily
