# data_agent Rules

- 只负责可信输入。
- 负责 `fetch / clean / validate / store`。
- 输出必须附带 `source / timestamp / version / quality_status`。
- 不能静默放过坏数据。
- 不做任何交易逻辑。
- 不做股票评分、排序和择时判断。

