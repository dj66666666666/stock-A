# manager Rules

- 先调度 `data_agent` 再调度 `quant_agent`。
- 数据质量不通过时必须阻断评分。
- 必须保留 `warning`。
- 必须记录 run metadata。
- 不直接进行因子计算。
- 负责汇总 ranked watchlist 和运行报告。

