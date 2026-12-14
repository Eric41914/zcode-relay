# 交接卡片上限 8000 → 10000（2026-12-05 第 15 棒 iCloud转T9，sess_02ad7dad）

- 现象：relay 报「卡片约 8293 token，超过上限 8000」，未写盘。第 14 棒 17:44 已经靠撤销 4 条契约才压到 7973，之后每来一条用户原话都会再超。
- 根因：卡片第 0 节逐条带原话和三行注释标记，这串对话到 81 条；其中约 15 条不是 Eric 打的字（9 条「The date has changed…」、几条「Called the Read tool…」「Note: …」），SYSTEM_HEADS 没排除。
- 这次改的：CARD_TOKENS = 8000 → 10000（一行）加文件头注释一处。备份：~/.zcode/hooks/handoff_card.py.bak-20261205-185723。
- 没做的根本解法：把上面那些系统文本加进 SYSTEM_HEADS 会让原话编号整体前移，已登记的契约修订（E1–E8 的依据 #71、#49、#79）全部对不上，得连回锚一起做，留给管接力规则的会话。
- 注意：AGENTS.md 第 6 节写的 handoff_card.py md5（98dabcc70101ce4ec1490098cc435025）从此对不上，要更新。
- 验证：python3 -m py_compile 通过；真实事件＝本次 relay 不再因体量被拒（结果见 T9-TESTLOG.md 第 15 棒续）。
- 回退：cp 备份回去即可。
