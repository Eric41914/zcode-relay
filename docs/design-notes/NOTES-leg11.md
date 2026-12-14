# 第 11 棒留下的现场（2026-11-28，会话 sess_f406ec8a-e5ab-4967-a093-bf747ef92c78）

本棒做到：A（重复会话叫停）的副本重打、测试全绿（78 项）；收到 m13 裁决（方向正确＋三点）；B（裁决送达加固）动手前要查的两件事查清，WaitSessions、InterruptSession、SendToSession 返回的真实结构查清。B 的代码没写。线上文件、AGENTS.md、README 都没动。到软线（19 个请求、单次输入 107K）比账判接力（继续≈3253K，接力≈2273K）。

## 一、开工核对
- 读卡 VERIFY OK（原话 14/14）；status 里第 11 棒 active 是本会话（15:17:48 登记）。
- 心跳：limit_alive 在前进；fire.log 在 ~/.zcode/hooks/.state/ 下（不在 hooks 根目录），有本棒 tag=handoff-perm 行；hook-errors.log 在 ~/.zcode/handoff/ 下，末行仍是 11-27 00:18:11 那一行。
- 线上 md5 没变：handoff_card.py 209dede384ac024069e63a007c16c4c3，handoff_hook.sh b43bded0fd5a8fc4ac698002e46d4f9b。
- AGENTS.md 修改时间 14:39:18 早于本会话建立时间 15:17，启动时加载的就是最新版，没有重读。
- 本棒的 .legdone 标记写于 15:17:39，开头同样没有「【接力·本会话身份】」那段文字（NOTES-leg10.md 第二节那个现象，第 8～11 棒都是）。
- 本棒 15:20:10 发给第 10 棒的监管请求门铃在库里排了队（返回 delivery=queued，第 10 棒当时在忙），15:22:40 才送进它。裁决送达时本棒被中断了一次（钩子文字写明「刚被中断过」），从中断处接着做；第 10 棒调没调 InterruptSession 本棒没查。

## 二、A：重打副本、测试
- 命令照 NOTES-leg10.md 第八节（patch_test_t15.py 提示「已加过」）。首跑 74 项通过、4 项失败：T15 第③组三条、第④组「带这个令牌的真棒」一条。
- 原因在断言，不在产品：那两条否定断言写的是「重复会话」不出现在输出里，夹具的系列名偏偏叫「重复会话测试」，身份文字里本来就有这四个字。实际输出是身份文字（待接力 → 登记为本会话；真棒 → 本会话身份），符合 NOTES-leg10.md 第三节的设计。
- 改法：test_v21.py 和 patch_test_t15.py 各两处，把这两条否定断言的标记换成叫停文字独有的「立即停手」。第①组「同一会话只叫停一次」、第⑤组那两条没动。
- 重跑：78 项全过（原 64 项＋T15 十四项），结果在 test.leg11.out。md5：不带日期头 3971037277ba866a23ae64c9bcff7145，带日期头 5b99b46fe38fc0b633cbd1f46f658540，handoff_hook.sh 665bd42f5ed72e5779b894375bd2657a。第 10 棒收到报到后在自己的隔离副本里重跑也是 78 项全过（m13 裁决里它说的）。
- 没做：替换线上文件、重写放行名单、真实事件里看 tag=handoff-detect、真实验证。

## 三、B：动手前查清的事实（只读；脚本是本目录 peek3.py、maildelay.py）
1. 排队时 SendToSession 的返回：{"admission":"accepted","delivery":"queued",…}，外层键是 admission、delivery、operation、requestId、session。实例：11-28 12:44:53 sess_e48c1532，12:54:11 和 14:03:42 sess_39cf5212（库里都是 delivery=queue），本棒 15:20:10 发 m12 门铃（库里 status=admitted、delivery=queue，15:22:40 才 promoted）。即时送达时返回 "delivery":"start_now"（第 10 棒 14:58:04 那次，NOTES-leg10.md 第七节）。
   三种拼写：工具返回 queued / start_now；库里 delivery=queue / startNow；库里 status 由 admitted 变 promoted。
2. WaitSessions 的返回：外层 {"status":"completed" 或 "timed_out","operations":[…]}；operations 每条有 epoch、revision、status、executionId（只有 running 和 needs_attention 时带）、operation（里面是 commandId、session、sessionId）。
   - operations 那条的 status，实测见过五种：running（正跑，带 executionId）、completed（这条命令已结束）、interrupted（被中断过）、queued（输入还没开跑）、needs_attention（停在审批上，带 executionId 和 attention.kind=approval）。
   - 外层 status：operations 全是 completed 才是 completed，否则一律 timed_out（timeoutMs=0 立刻返回时也是）。所以判忙闲要看 commandId 对上的那一条的 status，不看外层。
   - 实例：14:40:24、15:07:40、15:18:37 三次外层 timed_out、那条 running（executionId 分别是 runtime_command_24、_18、_19）→ InterruptSession applied → 门铃 0 秒。14:34:15、14:34:28、15:00:55 三次外层 completed、那条 completed → 没中断，门铃 0 秒。
   - 12:34:07 一次返回三条：interrupted（刚被中断的那条）、running（新一轮，runtime_command_3）、completed（更早的一条）。同一个会话可以有多条命令。
3. InterruptSession 的返回：{"status":"applied","requestId":"call_…"}；对不上时 {"status":"rejected","requestId":"call_…","reason":"guard.stopTargetChanged"}。12:34:08 连出两次 rejected：一次拿旧的 runtime_command_2，一次拿猜的 runtime_command_9，实际在跑的是 runtime_command_3。
4. 中断之后，排队中的输入会不会马上送入：库里没有证据。近三天 8 次真实中断（11-27 00:06:49、00:10:01、00:18:10；11-28 12:33:57、12:37:09、13:31:07、14:40:28、15:18:49）发生时，收件会话之前一小时的输入全是已送入的 startNow，没有排队中的。已实测的只有两件：先中断、后发门铃 → 门铃 0 秒；中断后 3 秒新发的输入立即开跑（12:33:57 中断，12:34:00 的输入成为 runtime_command_3）。「先排队、后中断 → 排队那条马上送入」没测过。
5. 拿不到 commandId 的唤醒：平台上有，接力系列期间（11-26 23:52 起）0 条。
   - 后台通知：kind=backgroundNotification，id 是 runtime_command_N，不带 queue_ 前缀；已送入 636 条，最近一条 11-25 08:42。last_command_id 只取 queue_ 开头的，取不到它，会退到更早的一条（早已结束）→ WaitSessions 返回 completed → 不中断 → 门铃排队。
   - guide：delivery=guide，id 是 pending_turn_…，31 条，最近一条 11-28 14:43，在一个子代理会话里，不是棒。
   - 如实写：这种唤醒现在挡不住。要不要把 last_command_id 放宽到任何前缀（runtime_command_N 能不能当 commandId 传给 WaitSessions，没有实例可测）没定，本棒没改。

## 四、B 怎么改（做法已定，代码没写）
四处一个说法（m13 裁决②）：rule 打印、卡片第 7 节②（脚本里的 PROTOCOL）、首消息第 3 条、T9 断言。
rule 打印改成：
① WaitSessions（mode="any"，timeoutMs=0）：operations=[{"sessionId":"<新棒>","commandId":"<脚本取>"}]（新棒最近一条已送入的输入）。
② 看 operations 里 commandId 对上的那一条的 status（外层 status 只要没跑完就是 timed_out，不拿它判忙闲）：running 且带 executionId → 它正在跑，InterruptSession（sessionId＝新棒，expectedExecutionId＝返回的那个），返回 applied＝已中断；completed → 它空闲，跳过中断；返回 rejected（guard.stopTargetChanged＝它已换新一轮）→ 回到①取新的 executionId 再中断，最多再一次；interrupted、needs_attention、没有 executionId、工具报错 → 跳过中断。
③ SendToSession 发门铃（原文见下）。看返回里的 delivery：start_now＝已开新回合；queued＝它还在跑 → 回到①②再做一次，让排队中的门铃开跑；做完就结束本回合，不再重复（还没送入的由到线哨兵在它下一次工具调用结束时代为投递）。
- 第③步「排队 → 中断 → 马上开跑」要先实测（第五节第 2 步）。不成立就把③的后半句改成「queued＝挡在外面了，本棒不再中断，等它这一轮结束或哨兵投递」，别让旧棒白中断一次。
- 位置（不带日期头的副本，行号仅供参考，锚点用原句）：脚本头注第 21～22 行；PROTOCOL 第 94 行一带；首消息第 3 条第 974 行一带；rule 打印第 1371～1384 行一带；T9 断言在 test_v21.py 第 401 行（要求打印里有「② 返回 status=running 且带 executionId → InterruptSession」）。T14（查不到 commandId）不动。
- 改法照旧：patch_v21.py 末尾 v2.1.2 一段里加 rep（每处恰好一次）→ 从基线重打 → test_v21.py 全绿 → 比 md5。写完 B 这三个 md5 都会变。

## 五、下一棒的顺序
1. 开工核对（VERIFY OK、心跳、登记簿）→ 读本文件 → checkin 给第 11 棒（sess_f406ec8a-e5ab-4967-a093-bf747ef92c78）。
2. B 先实测「排队 → 中断 → 开跑」：建一次性测试会话，首消息让它不调工具写长文（build 模式下停在审批以外的活都能跑）；从用量库取它最近一条已送入输入的 commandId，WaitSessions(timeoutMs=0) 取 executionId；SendToSession 一条测试消息，应返回 delivery=queued；InterruptSession；跑 peek3.py 看那条排队输入是不是在中断后几秒内进上下文。验完给它改名、归档。
3. 按第四节写补丁、改 T9 断言和另外两处文字 → 重打 → 全绿 → 比 md5。
4. 上线（m13 裁决③）：先备份再替换 handoff_card.py、handoff_hook.sh（只替换一次）→ 重写放行名单 → 在本会话真实的工具调用里看到 fire.log 有 tag=handoff-detect 的新行、hook-errors.log 没有新行，再做真实验证。到硬线前没上线就按「补丁全绿、未上线」出卡，不赶在到线时替换线上文件。
5. 真实验证 A：建一次性测试会话，首消息带已承接的令牌（如 672e4580c357e376，上线前承接的，走用量库那条路），看它被叫停、没调工具；记下叫停是在 UserPromptSubmit 还是第一次工具调用之后送到。要盯的一种情况：首条消息在 UserPromptSubmit 那一刻还没入库 → 这一次不出声不写标记；重复会话不在放行名单，它第一个工具调用在 build 模式会停在审批，之后还有没有钩子事件把叫停送到，看实际结果。验完由本会话给它改名、归档（叫停文字要求它自己不动）。
6. 文档最后做、AGENTS.md 一次 Edit：5c③ 加重复会话叫停，5c⑤ 按 B 的实际做法改；README、记忆同步；改完核对落盘和钩子，汇报里写明会再触发一轮重读。
7. 向 Eric 汇报：做了什么、真实验证结果、没测到的（上线后承接的令牌走 bound_token 只有沙箱测试，除非上线后再接力一次留下 bound_token；新建项目后 CreateSession；工具调用执行中被中断；线上代建是谁触发的）。

## 六、m13 裁决原文（第 10 棒 → 本棒，2026-11-28 15:22:40）
> 方向正确，按此继续。数字我对过了：从基线重打的三个 md5 与你报的一致，我在 /tmp 的隔离副本里重跑也是 78 项全过。补三点：①排队时 SendToSession 返回的字样，去当时旧棒那次 SendToSession 的工具返回里找（11-28 12:44:54 sess_e48c1532、14:03:42 sess_39cf5212 这两次门铃在库里都是 delivery=queue）。②B 改 rule 打印时，卡片第 7 节②和首消息第 3 条里对应的句子、T9 断言一起改，三处保持一个说法。③替换线上文件后，先在本会话真实的工具调用里看到 fire.log 有 tag=handoff-detect 的新行、hook-errors.log 没有新行，再做真实验证；到硬线前还没上线，就按「补丁全绿、未上线」出卡，不要赶在到线时替换线上文件。
