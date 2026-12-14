# 2026-12-02 哨兵 v6.2：到线提醒自带比账结果（全局规则体检）

- **线上文件**：`~/.zcode/hooks/session_limit_check.sh` 从 v6.1（md5 7907d8e17598212d2210a9ea287bf1ce，备份 `session_limit_check.sh.bak-20261202-v61`）打到 v6.2，md5 `0acadd804f62c2d63327ac931802e17f`，11,587 字节，23:52 上线。
- **改了什么**：到线、软提醒两个分支在打印前自己跑 `handoff_card.py cost`（只读用量库），把结果嵌进 additionalContext，AI 不必再花一个请求去跑；cost 跑不出来就回退旧文字（让 AI 自己跑）。注入成功时在 `~/.zcode/hooks/.state/cost_inject.log` 留一行（时间 sid 请求数 最近输入）。
- **为什么**：用量库近 7 天主对话里手动跑 cost 445 次、约 1.04 亿 token（占输入 9.2%），而判法在 120 个请求以内都是继续更省。
- **怎么打的**：`patch_sentinel_v62.py`（本目录有副本）。用法 `python3 patch_sentinel_v62.py 源目录 输出目录`，锚点全部恰好一次才写盘；对本目录的 v6.1 草稿副本打出的结果与线上逐字节相同。
- **测试**：`sb_test.py`（本目录有副本）13 项，假 HOME＋假用量库＋沙箱里的 handoff_card.py 副本，不碰线上登记簿。
- **接力注意**：以后从 `.hook.base.sh` 重打哨兵时，在 `patch_sentinel.py` 之后接着打 `patch_sentinel_v62.py`，否则这次改动会被盖掉。AGENTS.md 审核用量细则第 5、5a、5b①、5c② 条已按 v6.2 改写。
- **看效果**：`python3 ~/tools/qa/rules_metrics.py`（基线 `~/tools/qa/rules_metrics_baseline.json`，2026-12-02 23:51 存）；`wc -l < ~/.zcode/hooks/.state/cost_inject.log` 数线上注入次数。
- **规则文件的依据与证据**：`~/.zcode/workspace/60fce380-dc02-4f65-a8c2-73fd62fd85e6/rules-review/`（sc-answer.md 是 ScienceClaw 的方案原文，stats.txt、stats2.py、stats3.py 是用量统计）。
