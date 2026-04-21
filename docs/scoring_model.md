# Scoring Model

## Core Weights

The stable stage version keeps the same fixed scoring structure:

- `intraday_strength`: 50%
- `chip_structure`: 30%
- `sentiment`: 15%
- `valuation_risk`: 5%

This version still treats `intraday_strength` and `chip_structure` as the core decision layer.
`sentiment` remains an auxiliary confirmation layer, and `valuation_risk` stays as a light penalty/filter.

## Candidate Output Fields

Each candidate in the ranked watchlist must include:

- `symbol`: stock code
- `total_score`: final weighted score
- `sub_scores`: factor breakdown
- `reasons`: explainable factor reasons for manual review
- `risk_flags`: light risk markers
- `sector_tags`: lightweight sector tags
- `theme_tags`: full theme tag set
- `primary_theme`: de-duplicated main theme attribution

## Factor Notes

`intraday_strength` uses lightweight A-share short-term proxies such as:

- volume ratio
- price speed
- VWAP relationship
- early high breakout
- turnover expansion
- opening 15m / 30m strength
- relative strength
- intraday drawdown penalty
- turnover persistence
- high-open fade penalty

`chip_structure` uses lightweight structure proxies such as:

- recent concentration proxy
- overhead supply proxy
- turnover efficiency proxy
- float suitability proxy
- intraday stability proxy
- 3-5 day turnover midpoint proxy
- prior high pressure proxy
- trapped volume penalty
- refined float suitability proxy
- abnormal volatility penalty

## Report Field Notes

The report keeps both structured JSON output and human-readable Markdown output.

Important report sections:

- `Top Candidates`: manual review entry list
- `Research Views`: total/intraday/chip/sentiment sorting views
- `Divergence Watchlist`: stock-level divergence cases
- `Sector / Theme Research Views`: theme aggregation without de-duplication
- `Main Theme Research View`: de-duplicated `primary_theme` aggregation
- `Main Theme Rotation Summary`: mainline label, rank, and focus priority
- `Intraday Action Cards`: lightweight action templates for intraday use
- `Detailed Candidate Blocks`: full explainable candidate detail

## Main Theme View Notes

`Main Theme Research View` groups candidates by `primary_theme` to reduce repeated reporting when one stock belongs to multiple themes.

Key fields:

- `theme_name`
- `unique_candidate_count`
- `avg_total_score`
- `theme_leader`
- `leader_score`
- `avg_intraday_strength`
- `avg_chip_structure`
- `theme_note`

`Main Theme Rotation Summary` adds:

- `rotation_label`: `强主线` / `观察主线` / `弱化主线`
- `rotation_rank`: current research priority order
- `rotation_priority_score`: sortable lightweight priority score
- `focus_action`: `重点盯` / `观察跟踪` / `降低优先级`
- `rotation_note`: short explanation for the label

## Intraday Action Card Notes

`Intraday Action Cards` are generated only at the report aggregation layer and do not flow back into core stock scoring.

Each card includes:

- `theme_name`
- `rotation_rank`
- `rotation_label`
- `focus_action`
- `action_focus`
- `action_risk`
- `action_note`

The mapping is intentionally lightweight and based on existing theme aggregation fields:

- `rotation_label`
- `focus_action`
- `leader_score`
- `avg_intraday_strength`
- `score_dispersion`
- `risk_flag_ratio`

Typical action focus templates:

- `看承接`
- `看回封`
- `看分歧转一致`
- `看突破确认`
- `看扩散跟随`
- `看风险回避`

Typical action risk templates:

- `防冲高回落`
- `防高开低走`
- `防分歧扩大`
- `防龙头独强`
- `防风险继续累积`
