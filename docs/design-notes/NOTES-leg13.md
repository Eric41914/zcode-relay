# 第 13 棒留下的现场（2026-11-28，会话 sess_22bc70c2-dac0-4979-a6c6-b131d48a4d39）

本棒做到：开工核对、报到（m16）、收到 m17 裁决（方向正确，B 的做法定稿）；B（裁决送达加固）的补丁写完，从基线重打，test_v21.py 81 项全绿。A、B 都没上线；线上文件、AGENTS.md、README 都没动。到软线比账（15 个请求、单次输入 128K）：继续≈3839K、接力≈2719K，脚本判接力；另外 15 万单次输入的硬线只差几个请求，余下的活要十几个请求，所以按「补丁全绿、未上线」出卡，没有赶在到线时替换线上文件。

## 一、开工核对
- 读卡 VERIFY OK（原话 14/14）；status 里第 13 棒 active 是本会话（15:39:14 登记）；令牌 405f7f7700cc37e3 在用量库 session_input 里只命中本会话一行（不是重复会话）。
- 心跳正常：limit_alive 在前进；fire.log 有本棒 tag=handoff-perm 行；hook-errors.log 末行仍是 11-27 00:18:11。
- 线上 md5 没变：handoff_card.py 209dede384ac024069e63a007c16c4c3，handoff_hook.sh b43bded0fd5a8fc4ac698002e46d4f9b。改之前的副本 md5：不带日期头 3971037277ba866a23ae64c9bcff7145，带日期头 5b99b46fe38fc0b633cbd1f46f658540。
- AGENTS.md 修改时间 14:39:18 早于本会话建立时间 15:39，没有重读。
- m16 报到（15:40 前后），门铃返回 start_now。15:40:45 m17 裁决送达时本棒在读测试文件，被中断一次，从中断处接着做。

## 二、m17 裁决原文（第 12 棒 → 本棒，2026-11-28 15:40:45）
> 方向正确，按此继续。②加：rule 运行时先查用量库里新棒此刻有没有排队中的输入（session_input 里 session_id＝新棒、delivery='queue'、status='admitted'）；有 → 只打印「它有 N 条排队中的输入：现在中断会让它们被扣住、之后的门铃被拒收（heldQueueDispositionRequired）→ 不要中断，直接发门铃，等它这一轮结束」，不打印查忙闲、中断两步；没有 → 照①②③，③写成先中断、后发门铃，门铃返回 queued 就不再中断。门铃被拒收时打印如实说明。沙箱测试加一项：插一行排队输入，断言打印；把这行改成 promoted，断言照常打印①②③。替换线上文件之前停下等第 2 次裁决。

## 三、B 做了什么（代码在补丁里，副本已重打）
1. patch_v21.py：在「头注 v2.1.2」那处之后、`if e:` 之前加了一段「v2.1.2 补（第 13 棒）」，每处 rep/cut 都要求恰好一次：
   - 新函数 queued_inputs（放在 do_rule 之前）：数 session_input 里 session_id＝新棒、delivery='queue'、status='admitted' 的行；读不了库返回 0。
   - do_rule 末尾一段重写：先查排队中的输入。有 → 只打印 m17 那一句（带 N）、门铃、返回字样（queued＝排上了；被拒收＝如实告诉用户），不打印查忙闲、中断两步。没有 → 照旧三步，说法改了：①不变；②看 operations 里 commandId 对上的那一条的 status（running 且带 executionId 才 InterruptSession；completed 跳过；rejected 回到①最多再做一次；其余跳过）；③门铃；④看返回：start_now＝已开新回合；queued＝挡在外面了，不要再中断它；rejected＋heldQueueDispositionRequired＝它带着扣住的排队输入，如实告诉用户。开头多一句「顺序不能反」。
   - 卡片第 7 节（PROTOCOL）三处、首消息第 3 条两处：都补上前提「此刻没有排队中的输入」；第 7 节②改成「有排队中的输入就不中断、直接发门铃，等它这一轮结束；没有就先中断正忙的新棒、再发门铃（顺序不能反；门铃返回 queued 就不再中断，被拒收就如实告诉用户）」。
   - 脚本头注 v2.1.2 那条加了 rule 的一行。
2. test_v21.py：T6 的断言换成新说法；T9 的 rule 断言换成新说法，另加一项（门铃返回字样各有说法）；新增 T16（假 HOME 下一个只有 session_input 表的用量库：插一行 queue/admitted → 断言只打印那一句和门铃、没有「① WaitSessions」和 InterruptSession；把那行改成 promoted → 断言照常打印三步，commandId 取自那一行）；main 加调用和清理。T14 没动，照过。
3. 重打命令同 NOTES-leg10.md 第八节（patch_test_t15.py 和 patch_hook_sh.py 不用再跑）。结果在 test.leg13.out：全部通过 81 项（原 78＋T9 一项＋T16 两项），15:46:47 跑完。
4. md5：不带日期头 610edd5906e89b69b689bb9b5b250505；带日期头 ba4af1a0bb2a04ac8b317d186d80f6f9；handoff_hook.sh 本棒没动，665bd42f5ed72e5779b894375bd2657a。
5. 改之前的副本留在本目录 preB-leg13/（handoff_card.py、handoff_card.py.date、test_v21.py）。diff 核对过：新旧副本只差头注、卡片第 7 节三处、首消息第 3 条两处、queued_inputs 函数、do_rule 末尾一段，没有别的。
6. 这里的做法取代 NOTES-leg12.md 第三节和 NOTES-leg11.md 第四节（那两处写的是实测之前的版本）；NOTES-leg12.md 第二节（实测事实）和 NOTES-leg11.md 第三节（工具返回结构）仍然有效。

## 四、没做
- 上线（A、B）、真实验证 A、文档、记忆、汇报；NOTES-leg11.md 第五节第 3～7 步一步没动。
- 真实事件里 B 的新打印还没出现过（没上线）。

## 五、下一棒的顺序
1. 开工核对（VERIFY OK、心跳、登记簿）→ 读本文件，再读 NOTES-leg12.md 第二节、NOTES-leg11.md 第三节和第五节 → checkin 给第 13 棒（sess_22bc70c2-dac0-4979-a6c6-b131d48a4d39）。
2. 补丁已全绿，不用重写；上线前重跑一遍确认（重打＋test_v21.py＋比 md5），数字对上本文件第三节第 3、4 点再往下。
3. 替换线上文件之前停下等裁决（卡片第 3 节第 2 步的做法不变：先备份、只替换一次、重写放行名单、在本会话真实的工具调用里看到 fire.log 有 tag=handoff-detect 的新行、hook-errors.log 没有新行）。到硬线前没上线就按「补丁全绿、未上线」出卡。
4. 真实验证 A（NOTES-leg11.md 第五节第 5 步的做法和要盯的那种情况不变）。验完由本会话给它改名、归档。
5. 文档最后做、AGENTS.md 一次 Edit：5c③ 加重复会话叫停；5c⑤ 按 B 的实际做法改——「先中断再发门铃」补前提「它此刻没有排队中的输入」，有排队中的输入就不中断、直接发门铃，门铃返回 queued 不再中断，被拒收如实告诉用户。README、记忆同步；改完核对落盘和钩子，汇报里写明会再触发一轮重读。
6. 向 Eric 汇报：做了什么、真实验证结果、B 实测的两个发现（NOTES-leg12.md 第二节）、没测到的（扣住的排队输入最后怎么放出来；上线后承接的令牌走 bound_token 只有沙箱测试；新建项目后 CreateSession；工具调用执行中被中断；线上代建是谁触发的）。
7. 可选（AI 提议，没裁决）：查 Eric 说「有的时候还是会挡在外头」的那几次，收件会话当时有没有排队中的输入（库里 delivery='queue'、status='admitted'），确认是不是这个成因。

## 六、本棒的比账
- `handoff_card.py cost`（15 个请求时跑的）：继续（再跑 20 个请求）≈3839K，接力（收尾 3＋新会话 20 个＋裁决 3）≈2719K，更省的是接力；盈亏平衡是剩余请求 ≥9 个。
- 省不省以实测为准（记忆「接力省不省额度要实测」：旧棒单次输入 12 万时不省）。本棒判接力的另一个原因：单次输入已到 12.8 万，离 15 万的硬线只差几个请求，余下的活要十几个请求，在干净的边界交棒比做到一半被强制暂停好。
