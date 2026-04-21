# Project Rules

- 本项目目标是构建稳定、可持续迭代、可扩展的 A 股中短线 / 日内机会发现系统。
- 不要构建大而全量化平台。
- 不要加入 LOF。
- 第一版不做自动下单。
- `intraday_strength` 和 `chip_structure` 是核心信号。
- `sentiment` 是辅助层，不允许喧宾夺主。
- `valuation` 只是过滤器和轻量惩罚项。
- 每个主要输出都应包含：`status` / `summary` / `payload` / `risk_flags` / `next_action`。
- 优先小模块、可测试模块。
- 配置尽量外置，避免硬编码阈值。
- 必须有类型注解。
- 必须有清晰 docstring。
- `README.md` 必须说明本地运行方式。
- 原始数据未经校验不得进入评分逻辑。
- 第一版优先 mock 数据可运行，再为真实接入预留 TODO。

