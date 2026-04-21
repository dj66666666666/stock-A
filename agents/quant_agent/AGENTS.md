# quant_agent Rules

- 负责 `scoring / ranking / filtering / backtest prototype`。
- 权重固定为：
  - `intraday_strength` 50%
  - `chip_structure` 30%
  - `sentiment` 15%
  - `valuation_risk` 5%
- 每个候选都必须输出 `reasons` 和 `risk_flags`。
- 不允许直接读取未经处理的原始数据源。
- 输出必须可解释，避免虚假高精度。

