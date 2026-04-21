# Report Usage Guide

## What The Report Is For

The report is designed for fast manual research, not automatic execution.
It should help answer three practical questions:

1. Which stocks should be reviewed first
2. Which themes are worth following as mainlines
3. What kind of intraday action or caution is more suitable right now

## Report Field Guide

### Candidate-Level

- `symbol`: stock code
- `total_score`: overall candidate score
- `sub_scores.intraday_strength`: intraday strength layer
- `sub_scores.chip_structure`: chip / structure layer
- `sub_scores.sentiment`: light sentiment layer
- `sub_scores.valuation_risk`: valuation and basic financial risk layer
- `reasons`: explainable factor evidence
- `risk_flags`: light warning flags

### Theme-Level

- `theme_name`: theme or topic name
- `candidate_count`: number of candidates in a theme-tag aggregation
- `unique_candidate_count`: number of candidates after `primary_theme` de-duplication
- `avg_total_score`: average theme strength
- `theme_leader`: top stock inside a de-duplicated main theme
- `leader_score`: leader strength
- `avg_intraday_strength`: average intraday drive inside the theme
- `avg_chip_structure`: average chip support inside the theme
- `score_dispersion`: internal score spread
- `risk_flag_ratio`: risk concentration inside the theme

### Rotation And Action Layer

- `rotation_label`: `强主线` / `观察主线` / `弱化主线`
- `rotation_rank`: mainline research order
- `rotation_priority_score`: sortable priority score for the same report run
- `focus_action`: `重点盯` / `观察跟踪` / `降低优先级`
- `action_focus`: what to watch intraday
- `action_risk`: what to guard against intraday
- `action_note`: short action template for human reading

## How To Use It

### Pre-Market

Use the latest report to prepare a short observation list:

- read `Main Theme Rotation Summary` first
- mark the top `rotation_rank` themes
- read `Intraday Action Cards` to turn theme labels into concrete watch points
- keep `Detailed Candidate Blocks` for the final symbol shortlist

### Intraday

Use the report as a quick scanning sheet:

- check `Top Candidates` and `Intraday Strength Top N` first
- compare with `Main Theme Rotation Summary`
- use `Intraday Action Cards` to decide whether the theme deserves breakout confirmation, follow-through tracking, or risk avoidance
- use `Divergence Watchlist` for names that are strong in one layer but weak in another

### Post-Market

Use the report as a review note:

- review whether high-ranked candidates actually showed continuation
- compare `theme` views with `main theme` views to judge whether overlap caused visual noise
- inspect `rotation_label`, `rotation_rank`, and `action_note` for tomorrow's preparation
- compare with the backtest summary only as a light sanity check, not as proof of alpha

## Practical Notes

- `strong` does not mean immediate buyability
- `weakening` does not mean no rebound attempt, only lower current research priority
- `action cards` are research prompts, not trading signals
- the system remains mock-first until the real data adapter is expanded and validated

## Source Acceptance Usage

When validating a real minute source, prefer `source-acceptance` over a single `score` run.

The acceptance report focuses on:

- `selected_source_counts`: whether the requested source is consistently selected
- `fallback_reason_counts`: how often routing falls back before validator-level checks
- `acceptance_mode`: whether the run is a live probe or a historical snapshot
- `trade_date` and `bar_frequency`: the exact historical validation context
- `gap_issue_counts`: which gap categories are most common
- `symbols_most_gap_prone`: which symbols more often trigger missing-bar style issues
- `symbol_stability`: whether bar counts stay stable across repeated runs
- `source_comparison_summary`: how the primary source differs from one backup source in bar-count output

This layer is for source validation and operational confidence.
It should be read before making any conclusions about the quality of factor ranking on real intraday data.

If the goal is a stable free-source validation loop, prefer:

- `--source baostock`
- `--trade-date YYYY-MM-DD`
- `--bar-frequency 5`

This mode is less suitable for intraday immediacy, but much better for repeatable stability diagnostics.

Recommended validated baseline:

```bash
python -m a_share_intraday_system.main --source baostock source-acceptance --runs 5 --trade-date 2025-04-18 --bar-frequency 5
```
