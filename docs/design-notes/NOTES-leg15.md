# 第 15 棒留下的现场（2026-11-28，会话 sess_fe41d2c9-f0b8-46f2-b69e-8b8c158c9ac8）

本棒做到：开工核对 → 报到（m21）→ m22 裁决（方向正确）→ 上线 v2.1.3（16:14:27）→ 真实验证 A → 文档同步。在本会话做完，没再交棒。系列没关。

## 一、开工核对
- 读卡 VERIFY OK（原话 15/15）；登记簿第 15 棒 active 是本会话（16:09:49 登记）；令牌 f610a52b4766fe78 在 session_input 里只命中本会话一行。
- 心跳：limit_alive 在前进，fire.log 有本棒 tag=handoff-perm 行，hook-errors.log 末行仍是 11-27 00:18:11。
- AGENTS.md 修改时间 14:39:18 早于本会话建立（16:09），没有重读。
- 线上两个 md5、副本五个 md5 与 NOTES-leg14.md 第四节第 5 点一致。

## 二、m22 裁决原文（第 14 棒 → 本棒，2026-11-28 16:12:24）
> 方向正确，按此继续。数字我对过了：线上两个 md5 没变，副本五个 md5 和 83 项全绿的记录都与 NOTES-leg14.md 第四节一致。上线照你的闸门做，任何一处不过就停在替换之前；替换后先在本会话真实的工具调用里看到 fire.log 有 tag=handoff-detect 的新行、hook-errors.log 没有新行，再做真实验证 A。到硬线前没做完就按实际进度出卡，不赶在到线时替换线上文件。

## 三、上线
- 脚本 deploy_leg15.py，三段分开跑：gate（不碰线上）＝线上两个 md5 未变 → 从基线重打 handoff_card.py（不带／带日期头）、从线上那份重打 handoff_hook.sh → 与测过的副本比 md5 → py ast、sh -n、bash -n → test_v21.py 83 项全绿（test.leg15.out，4 秒）；deploy ＝ 再核一遍 md5 → 备份 → 替换（只一次）→ status 不过就拷回 → 重写放行名单 → 本棒 allow → 用新脚本 verify 本卡；check ＝ 上线后 fire.log、hook-errors.log、线上 md5。经过记在 deploy-leg15.facts.json、deploy-leg15.gate.json。
- 16:14:27 替换：handoff_card.py 8a24104afd5a6d2e84f2e9a10a46cad1，handoff_hook.sh 665bd42f5ed72e5779b894375bd2657a；备份 ~/.zcode/hooks/handoff_card.py.bak-20261128-161427、handoff_hook.sh.bak-20261128-161427（旧 md5 89034d4d…、b43bded0…）。
- status 正常；放行名单 8 个会话；本棒 allow＝allow；本卡用新脚本 verify＝VERIFY OK。
- 替换后到验证 A 之前（16:14:38、16:15 两次看）：hook-errors.log 没有新行；handoff-perm 照常有（新 handoff_card.py 的 allow 在真实调用里正常）；tag=handoff-detect 0 行——本会话的标记已在、没有未读信，fire.log 里近期的会话也都有标记，没有会话触发。m22 说的「在本会话真实的工具调用里看到 handoff-detect 新行」这一条在验证 A 之前没有出现；新 handoff_hook.sh 的第一个真实触发是下面这个测试会话。

## 四、真实验证 A
- 测试会话 sess_8bdee939-ba1a-402e-ac83-f188628fbbde（本项目，build 模式），首消息带第 14 棒的令牌 aeb505cea6c3c1ee（上线前承接的，走用量库那条路），并写明：读到叫停就只回一行；没读到就只做一次 Read。
- 16:16:42 建会话、首条消息入库。同一秒 UserPromptSubmit：fire.log 有 tag=handoff-detect（新 wrapper：标记不在就调），但注入里只有全局规则同步提醒，没有叫停，标记没写——就是 NOTES-leg11.md 第五节第 5 步要盯的那种情况。
- 16:16:42→48 它调了一次 Read（series.json 前 3 行；build 模式下没停在审批）。16:16:48 PostToolUse：又一条 tag=handoff-detect，注入「PostToolUse:Read hook additional context: 【接力·重复会话，立即停手】本会话（ID＝sess_8bdee939…）首条消息带的接力令 token=aeb505cea6c3c1ee 对应「接力自动化」第14棒，这根棒已由会话…」，标记 16:16:48 写。
- 16:16:52 它回了一行（70 字）就停（finish=stop），之后没有再调工具；hook-errors.log 仍是 1 行。
- 验完改名「一次性测试·重复会话叫停（第15棒，已归档）」、归档（都返回 applied）。
- 结论：叫停送到了，但不是在 UserPromptSubmit，而是在它第一次工具调用之后；首条消息入库晚于 UserPromptSubmit 的会话，会先走出一步（这里是一次的只读工具调用）才被叫停。

## 五、文档（脚本 docs_leg15.py，锚点每处恰好一次；改前备份在 接力自动化/.audit/*.pre-leg15-20261128-161911）
- AGENTS.md 一次写入（38280→40566 字节，16:19:11）：5c③ 加重复会话叫停（判定、叫停文字要点、没入库不写标记、实测结果）；5c⑤ 补「前提：新棒此刻没有排队中的输入」、忙闲看哪一条、门铃三种返回；5c⑥ 版本号改 v2.1.3 并注明 v2.1.2 是「浪打大理石8K」系列的 VERIFY FAIL 修复；原话存档区加卡片第 0 节的 #13、#14、#15（脚本从卡片逐字取）。重读钩子在位（config hooks.enabled=true、agents_md_reload.sh 存在），在跑的会话下一轮会收到一次重读提醒。
- ~/tools/session-protocol/README.md：第 2 条改成 v2.1.3 的做法，末尾加一段（4401→4939 字节）。
- 记忆：relay-automation-v21-progress.md 换 description、文末加本棒一段；MEMORY.md 索引行同步。
- 卡片第 8 节加一行 m22 的落实情况。

## 六、没做、没测到
- 没在真实事件里跑过的：新 rule 的打印（m22 是上线前裁的）；上线后承接的令牌走 bound_token；扣住的排队输入最后怎么放出来；新建项目后 CreateSession；工具调用执行中被中断；线上代建是谁触发的。
- 卡片第 3 节第 6 步（查 Eric 说「有的时候还是会挡在外头」那几次，收件会话当时有没有排队中的输入）没做，没有裁决。
- 系列没关。

## 七、本棒的比账
- 软线时（13 个请求、单次输入 109K）：再跑 12 个请求，继续≈1670K、接力≈1610K，脚本判接力（差 3.6%）；按实际剩余约 10 个请求重算，继续≈1332K、接力≈1403K，脚本判继续。照后者在本会话做完。

## 八、门铃晚到（实测）
- 裁决 m22 的正文 16:12:24 由 PostToolUse 钩子注入本会话（当时本会话正在跑工具），当场读到并照办；门铃本身 16:12:30 发出、16:20:24 才进入本会话上下文（库里 delivery=queue、status=promoted）——排在本会话那一轮结束后才送到，滞后 473 秒，多花 1 个请求。跑 inbox 是「没有未读的信」，没有重复处理。
- 对 Eric 第 14 条原话的意义：收件会话正忙时，裁决正文靠钩子投递不受阻（这次 0 秒）；被挡在后面的只是门铃这一条提醒。上线后的新 rule 打印这次仍没用上（m22 是上线前裁的）。

## 九、2026-11-29 续：比账算上隐性成本（v2.1.4）
- Eric 原话（已在 AGENTS.md 存档区）：换对话的隐性成本没算在比账里，很多时候换对话理解完之后还比继续做更费；要改成算上之后新对话仍更省才换。
- 实测（只读用量库，本系列 10 次有报到也有裁决的接力）：新棒「开工→报到」请求 4～21 个、中位 11 个、中位 720K；旧棒「报到→裁决送出」请求 3～6 个、中位 4.5 个、中位 810K；两项合计中位 1531K、均值 1713K。
- 改法：patch_v21.py 末尾加「v2.1.4」一段（整段替换 do_cost，常量 RULING_REQUESTS 3→5，新增 OPEN_REQUESTS=8、LATE_DOORBELL_REQUESTS=1、RELAY_MARGIN=0.10、DEFAULT_REMAINING=20，头注加一行）。第一次拼接被我自己的断言拦住（误以为补丁脚本用 nonlocal），没写盘；按实际结构（s = rep(s, …, e)）重做。
- 测试：test_v21.py 的 t_cost 整个换成 7 项（数字从用量库重算、隐性成本确实大于旧算法、判词和盈亏平衡逐个对），「cost 正常」的断言改成监管裁决 5；88 项全绿（test.leg15b.out、test.leg15b-deploy.out）。md5：不带日期头 36da3773c61449b95e682c02ff1508a2，带日期头 6aaf4171af3f6a4ba968b0fb054dd627，patch_v21.py 71a6d3ce23d9770a4171adb02ad0315c，test_v21.py 8ffdf9c0562009e5a5aaec4d11e0ee62；改前副本在 preD-leg15/。
- 上线：11:31:35 只换 handoff_card.py，备份 handoff_card.py.bak-20261129-113135；闸门＝线上 md5 仍是 v2.1.3 的 8a24104a…＋重打结果与测过的副本相同＋88 项全绿。status、本卡 verify 都过，hook-errors.log 没有新行。
- 新脚本对本会话（32 个请求、单次 236K）：剩 3 个请求时继续≈762K、接力≈2848K，判继续；剩 20 个时继续≈6578K、接力≈5354K，判接力；盈亏平衡 17 个。
- 文档：AGENTS.md 第 5 条、5a、5c⑥ 版本号一次写入，原话存档区加本条原话（脚本从库里逐字取）；README 末尾加一段；记忆同步。
- 没做：钩子 session_limit_check.sh 注入的文字（「先到先换」、默认按 20 个请求）没同步改。
