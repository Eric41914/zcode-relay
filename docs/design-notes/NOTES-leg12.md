# 第 12 棒留下的现场（2026-11-28，会话 sess_d3fd55c1-3440-47d1-ac29-5921069189b3）

本棒做到：开工核对、报到（m14）、收到 m15 裁决（方向正确）；B 的实测做完，结果推翻了 NOTES-leg11.md 第四节第③步的后半句（见第二节）。B 的补丁没写；A、B 都没上线；线上文件、AGENTS.md、README、patch_v21.py、test_v21.py 都没动。到软线（11 个请求、单次输入 104K）比账：继续≈3335K、接力≈2713K，判接力。

## 一、开工核对
- 读卡 VERIFY OK（原话 14/14）；status 里第 12 棒 active 是本会话（15:28:25 登记）。
- 心跳正常：limit_alive 在前进；fire.log 有本棒 tag=handoff-perm 行；hook-errors.log 末行仍是 11-27 00:18:11。
- 线上 md5 没变：handoff_card.py 209dede384ac024069e63a007c16c4c3，handoff_hook.sh b43bded0fd5a8fc4ac698002e46d4f9b。副本 md5 没变：不带日期头 3971037277ba866a23ae64c9bcff7145，handoff_hook.sh 665bd42f5ed72e5779b894375bd2657a（带日期头那份本棒没算）。
- AGENTS.md 修改时间 14:39:18 早于本会话建立时间 15:28，没有重读。
- 15:30:21 之前 checkin m14（写信箱）；门铃 15:30:21 发出（返回 start_now）。15:30:32 裁决 m15 送达时本棒正做只读准备，被中断一次，从中断处接着做。
- m15 裁决原文（第 11 棒 → 本棒）：「方向正确，按此继续：实测用的测试会话拿不调工具的长输出占住，验完改名、归档；替换线上文件前停下等裁决。」

## 二、B 实测：排队 → 中断 → 会不会开跑
脚本 exp_leg12.py（只读，用法 python3 exp_leg12.py <测试会话ID> <本会话ID>），完整输出存在 exp.leg12.out。
测试会话 sess_df3f29cb-01c0-4320-8d64-741cae85505f（项目 zcode改装；首消息让它不调工具、把 1 到 30000 逐行写出来）。
1. 15:32:46 建会话（CreateSession 返回 start_now）。15:32:50 WaitSessions(timeoutMs=0)：外层 timed_out，那条 running，executionId=runtime_command_90。
2. 15:32:51 SendToSession 测试消息 1 → 返回 admission=accepted、delivery=queued；库里 delivery=queue、status=admitted。
3. 15:33:10 InterruptSession（expectedExecutionId=runtime_command_90）→ applied；测试会话 15:33:10.665 写入「[Request interrupted by user]」。
4. 之后 15:33:18、15:33:32、15:34:02、15:36:09 四次查库：测试消息 1 一直是 queue/admitted，没进上下文；WaitSessions 里被中断的那条 status=interrupted，测试消息 1 status=queued。中断后约 3 分钟没有开跑。
5. 15:34:14 再发测试消息 2 → 返回 admission=rejected、delivery=none、reason=heldQueueDispositionRequired；库里那行 delivery=startNow、status=cancelled。
6. 验完改名「一次性测试·中断排队实测（第12棒，已归档）」、归档（都返回 applied）。它还带着那 1 条扣住的测试消息（内容无害：让它只回一个「好」字）。
库里怎么认（近三天 session_input 按 delivery、status 分组）：startNow/promoted 205 条；queue/promoted 49 条（排队后在某一轮结束时送入）；queue/admitted 1 条（就是这条扣住的）；startNow/cancelled 1 条（被拒的那条）；guide/promoted 1 条。→ 此刻在排队＝delivery='queue' 且 status='admitted'。
结论：
- 「排队 → 中断 → 马上开跑」不成立。中断只让中断之后新发的输入立即开跑（先中断、后发，门铃 0 秒，已实测多次）；中断前已排队的那条被扣住，不自己送入。
- 被中断的会话带着扣住的排队输入时，新发的输入一律被拒收（heldQueueDispositionRequired）。所以：旧棒先发了门铃（排了队）再去中断，或者新棒本来就带着排队中的输入时被中断，裁决就送不进去，新棒停在被打断的地方。
- 现有工具里没有「处理扣住的排队输入」的调用（SendToSession 只有 sessionId、prompt、retryOf）。扣住的输入最后怎么放出来没测到：约 3 分钟内没放；界面上的处理没看；OpenSession 没试。
- 这很可能是 Eric 第 14 条原话（裁决有时因为新对话在思考被挡在外头）的一种成因；他遇到时是不是这一种，本棒没查到记录，这句是推断。

## 三、B 的做法因此怎么改（代码没写；替换线上文件前要裁决）
rule 打印：
- 开头加一步（AI 提议，m15 没裁过这一条，因为发现它在裁决之后）：脚本从用量库查新棒此刻有没有排队中的输入（session_input 里 session_id＝新棒、delivery='queue'、status='admitted'）。有 → 打印「它有 N 条排队中的输入：现在中断会让它们被扣住、之后的门铃被拒收（heldQueueDispositionRequired）→ 不要中断，直接发门铃，等它这一轮结束」，不打印查忙闲、中断两步。没有 → 照下面①②③。沙箱测试加一项（库里插一行排队的输入，断言打印）。
- ① 不变。
- ② 按 NOTES-leg11.md 第四节（看 commandId 对上的那一条的 status；rejected 回到①最多再一次）。
- ③ 改成：先中断、后发门铃，顺序不能反。门铃返回 delivery=start_now＝已开新回合，结束本回合；返回 queued＝挡在外面了，不要再中断它（中断前已排队的那条中断后不会开跑，之后再发的门铃一律被拒收，2026-11-28 实测），结束本回合，等它这一轮结束时排队的那条自己送入（实例：11-28 15:20:10 排队、15:22:40 送入，NOTES-leg11.md 第一节）。被拒收（heldQueueDispositionRequired）＝它带着扣住的排队输入，本棒没有办法，如实告诉用户。
- 四处一个说法（m13 裁决②）：rule 打印、卡片第 7 节②、首消息第 3 条、T9 断言。test_v21.py 里引用旧说法的断言在第 267、269、270 行一带（「这就是暂停点：…」「先中断正忙的新棒、再发门铃」）和第 399～403 行（T9）；T14（查不到 commandId）不动。副本里要改的位置：头注第 21～22 行、PROTOCOL 第 94 行一带、首消息第 973～977 行一带、rule 打印第 1371～1385 行一带。
- 改法照旧：patch_v21.py 末尾 v2.1.2 一段里加 rep（每处恰好一次，加在「头注 v2.1.2」那处之后、`if e:` 之前）→ 从基线重打 → test_v21.py 全绿 → 比 md5。
- 文档那一步要注意：AGENTS.md 5c⑤、卡片第 7 节、首消息里「正在思考或跑工具时先中断这一次执行再发门铃」都要补上前提「它此刻没有排队中的输入」。

## 四、没做
- B 的补丁、重打、测试、上线；A 的上线和真实验证；文档、记忆、汇报。清单同 NOTES-leg11.md 第五节第 3～7 步，一步没动。

## 五、下一棒的顺序
1. 开工核对（VERIFY OK、心跳、登记簿）→ 读本文件和 NOTES-leg11.md → checkin 给第 12 棒（sess_d3fd55c1-3440-47d1-ac29-5921069189b3）。
2. 按第三节写 B 的补丁和测试 → 重打 → 全绿 → 比 md5。
3. 替换线上文件之前停下，等第 2 次裁决（m15 也要求替换前等裁决）。
4. 之后的顺序不变：上线（先备份、只替换一次、重写放行名单、本会话真实工具调用里看到 tag=handoff-detect、hook-errors.log 无新行）→ 真实验证 A → 文档（AGENTS.md 一次 Edit，5c③ 加重复会话叫停、5c⑤ 按上面改）→ 汇报。到硬线前没上线就按「补丁全绿、未上线」出卡。
