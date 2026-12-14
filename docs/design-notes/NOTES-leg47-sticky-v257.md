# NOTES — handoff_card.py v2.5.7（sticky 修法＋leg-info）· 2026-12-10 达芬奇API·第 47 棒

## 触发（Eric 2026-12-10 原话）
> 在那个达芬奇 API 第47磅的时候。出现一个问题，就是说是执行的时候，就是上下文要超50万了，但是还没有接力。就是接力的那个事情落不到他上头。迅速改好，并且让所有的对话都可以正常接力。

## 排查实证（用量库＋登记簿＋转录）
- 第 47 棒（sess_57ba9a7b，17:23–18:47，165 请求）：到线哨兵 17:56:27 已注入接力提醒（cost_inject.log cnt=43 V=relay、.limit 标记「43 +38.3」），此后按 v6.4 规则静音（再提醒要 S50 再高 10 个百分点，当天没到）；棒本身一直干到 442K，直到 Eric 18:46:46 打「赶紧接力，接力本地模型」，relay 一次跑通（18:47 VERIFY OK→第 48 棒 local Qwen4 开工，19:21 仍在跑，62 请求）。提醒发了、棒没接住——「落不到他上头」的直接经过。
- 同一天 13:55（第 45 棒 sess_113c496c）：该会话要带 `--series-name 派活网页` 开第二个系列，被 do_relay 的 guard 钉死——`by_session` 是单向的（一个会话只记一个系列），第 45 棒已记在「达芬奇API」且 handed_off，走不进建系列分支、又被「已经交过棒」拦。第 45 棒当场手改 `info[0].get("status")` → `info[1].get("status")`（备份 handoff_card.py.bak-20261210-135614＝v2.5.6 md5 4f5b85…，改后 md5 99c50f…）才跑通。该改动没留注释、没进 AGENTS.md 版本行，AGENTS 里的 md5 从此失真。

## 修法（v2.5.7，md5 f6908e6049377d1c7aba77f84d54676d）
1. do_relay：归属判断看棒状态、不看系列状态（13:55 应急的那一行固化＋补注释）。已交过棒的会话显式带 `--series-name` 时第一分支不成立、落进建系列分支（该分支自己写 by_session），旧系列的归属不动。
2. 新增 `leg-info --session <ID>` 诊断子命令：查一个会话在登记簿里的归属（系列、棒次、状态）。这次排查花的主要时间就是在手翻 series.json。
3. AGENTS.md 版本行：v2.5.6→v2.5.7、md5 更新、Studio 待同步标注。

## 审核收口（qa-reviewer 本地 Qwen4，问题清单 5 条＋未核实 2 条）
- R-01（sticky 分支与 info[1] 改动冗余）：属实——不带 sticky 分支，handed_off＋名字也落进建系列分支，结果相同。已删 sticky 分支、把注释挪到 info[1] 那行，重测 A/B/C 全过。
- R-02（同名重跑）：补测（沙盒 C 用例）——同名重跑会建出重名系列，`find_series` 报「有 2 个系列都叫『沙盒丙』，请用系列 ID：…」指路，不静默错乱；行为记录在 AGENTS.md 版本行，不加代码。
- R-03（do_leginfo 用 hit.get("leg") 与 leg_info 的 hit["leg"] 取法不一）：风格偏好，记录在案不阻塞（do_leginfo 是防御式读法，leg_info 是老代码，各自成立）。
- U-01（md5）：已核——主文件 73b725…（简化前）→ f6908e…（简化后），备份 4f5b85…＝v2.5.6。
- U-02（测试数字）：全部来自本会话对 cost_inject.log、用量库、series.json 的实际查询（cnt=43 V=relay 行、165 请求、442K peak 都在转录里）。

## 测试输出（2026-12-10 19:2x，本机）
- `python3 -m py_compile handoff_card.py` → COMPILE-OK
- leg-info 真数据三条：sess_113c496c→「派活网页」第1棒 handed_off；sess_57ba9a7b→「达芬奇API」第47棒 handed_off；不存在的会话→「登记簿没有这个会话的归属」。
- 沙盒回归（HANDOFF_REGISTRY 指向 series.json 副本，第 45 棒会话）：
  - `relay --series-name 沙盒甲 --project 2b007d6d…` → VERIFY OK、新建「沙盒甲」第1棒、by_session 改指新系列；
  - 同一会话再 `relay --series-name 沙盒乙` → VERIFY OK、再建新系列（sticky 可重复）；
  - `relay`（不带 --series-name，第 47 棒会话）→ 维持旧报错「这是本任务第一次接力：请用 --series-name…」。
- 登记簿扫描：无卡在 pending 的棒；47 个系列全部正常。
- 沙盒在真 checkpoints/ 里留下 2 个孤儿目录（S261210-192015-963b、S261210-192015-8b0b），已删。

## 没动的（说明）
- 到线哨兵 v6.4 的 relay 再提醒静音规则（S50 再高 10pp 才提醒）是 Eric 2026-12-05 定的参数，没改。第 47 棒「提醒发了没接住」属于模型执行层，不是哨兵机制坏了；如再发生，候选改法＝提醒发出后棒仍 active 且过了 N 个请求就升级措辞再提醒一次——等 Eric 拍板。