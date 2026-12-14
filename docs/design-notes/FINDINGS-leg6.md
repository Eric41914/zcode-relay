# 第 6 棒查清的事实（2026-11-28，会话 sess_3063089a-05bb-4402-bec1-31aa01a66315）

> 说明：文末 D 节是第 6 棒自己交棒时的时间线，B 节的原因在这一例里同样出现。

全部来自只读打开的用量库 ~/.zcode/cli/db/db.sqlite、工具返回和 perm.log。查看脚本：本目录 peek.py（一个会话的收件和消息）、peek2.py（某时刻之后的消息、工具状态、运行记录）。

## A. 中断送达实测（只用了一次性测试会话）

- 测试会话 sess_705a8b7f-47ab-4d9b-becb-4b4e12f5c240，项目「自动化实验」（8b3337f9-dfbc-4e07-a434-167ec551c7ce），标题「中断送达测试·一次性」，build 模式，GLM-5.4。核完已归档。
- **第一轮（没赶上）**：CreateSession 12:30:28，提示词数到 4000。WaitSessions（建会话那次的 commandId，timeoutMs=0）返回 status=running、executionId=runtime_command_1、revision=29。它 12:32:20 数完（message seq 8：in=31996 out=14762，用了 111 秒）。
- **第二轮**：
  - SendToSession 12:33:39（数到 12000），commandId=app-control-f990fd83ba22c918…；WaitSessions 返回 running、executionId=runtime_command_2、revision=14827。
  - InterruptSession（expectedExecutionId=runtime_command_2）返回 applied（requestId call_c735a56e88da48549a4ab8de）。
  - 被中断的请求：message seq 10，12:33:39.260→12:33:57.853，error.code=model_request_cancelled（errorPhase=stream，turnResult=cancelled），tokens in=0 out=0。已生成的 1~251 留在 part 表（896 字符）。随后插入一条合成 user 消息「[Request interrupted by user]」（source=interrupt_marker，12:33:57.854）。
  - 门铃 SendToSession 约 12:34:00（commandId app-control-b9c773327939e77…）：返回 delivery=start_now；session_input 是 delivery=startNow、status=promoted，创建和送入都是 12:34:00，离中断 3 秒。
  - 续数：message seq 13，12:34:00→12:38:34，finish=stop，in=55128 out=42821。文本是「门铃收到」＋252…12000（逐个连续）＋「数完了」。
- **事后用旧 commandId 再查**：建会话那次→completed（没有 executionId）；f990（被中断的那次）→interrupted（没有 executionId）；门铃那次 b9c7→running、executionId=runtime_command_3、revision=17212。
- **用错的 id 中断**：runtime_command_2（已过期）和 runtime_command_9（不存在）都返回 rejected，reason=guard.stopTargetChanged。
- **ListSessions 的 status**：测试会话 12:33:39、12:34:00 两次显示 idle（当时 WaitSessions 报 running）；本会话运行中显示 unknown。
- **第 5 棒对第 6 棒做的一次真实中断**（第 5 棒自述，本会话库里对得上）：用建第 6 棒那次的 commandId 跑 WaitSessions(timeoutMs=0)，返回 running、executionId=runtime_command_64，InterruptSession applied；12:38:58 本会话出现中断标记，紧接着门铃送入。当时第 6 棒只有 1 条输入，一直在第一轮里。
- 库里没有存 runtime_command 编号的表（session_entry、message、part、session_input 里只在工具输出中出现过）。
- **解释（第 6 棒的，不是实测结论）**：executionId 只能向「仍在运行的那条命令」的 commandId 去问。旧棒能用的 commandId 有三个来源：它建新棒那一次（新棒还在第一轮时有效）、它自己发给新棒的上一条门铃、库里 session_input.id（形如 queue_<commandId>，新棒最近一条已送入的输入）。

## B. 第 4 棒的门铃压了 18 小时

- 第 4 棒 sess_7b8a1a7d-4893-4354-9174-d6731957ed5b，message seq 55：模型请求 16:21:58 开始，16:22:14 发出 RenameSession（给自己改名）和 CreateSession（建第 5 棒，token 38a7998b6cca3d58）。
- 两个工具 part 的 state.time：RenameSession start=11-28 11:14:29、end=11:14:30；CreateSession start=end=11-28 11:14:30。发出后 18 小时 52 分才执行。
- session_entry：11-28 11:14:29.866 session_mode_changed，build→yolo，source=command（interactionId perm_24e4d973…；推断是 Eric 操作）。紧接着 11:14:30 写入 step-finish 和两条 PostToolUse 上下文（m5 的信这时才由哨兵投递）；排队的两条门铃（11-27 16:12:09、16:40:44 入队）在 11:14:31、11:14:33 送入；11:14:30、11:14:31、11:14:33 三次模型请求被取消（tokens 全 0），11:14:33 中断标记。
- **perm.log（放行审计）**：第 4 棒最后三条放行是 11-27 16:20:08 RenameSession、16:20:11 Bash、16:21:55 Bash（跑 relay 的那条），之后没有它的任何放行记录。第 5 棒一样：最后一条是 11-28 12:28:21（跑 relay 的那条），之后没有；它在 12:29:16.472 被切到 yolo（source=command），建第 6 棒的调用才执行，离 relay 55 秒。
- **代码**：handoff_card.py 的 rewrite_allow（543~555 行）只把 status=active 的棒写进放行名单；do_allow（1317 行）只给 status=active 的棒放行；relay 一跑旧棒就成了 handed_off。handoff_perm.sh 对不在名单里的会话直接 exit 0，不出决策，于是走 build 模式的审批。
- **原因**：旧棒跑完 relay 后被移出放行名单，它后面还要做的改名、建会话、adopt 都是 build 模式下的审批。没人批，这一轮就一直不结束，排队的门铃全被压住。
- **附带查清**：第 5 棒卡片第 2 节第 4 条那个多出来的会话 sess_20be466c-c141-4559-9cce-b873d06fac30，是第 4 棒那次被压了 18 小时的 CreateSession 在 11-28 11:14:30 执行时建出来的（首条消息带 token 38a7998b6cca3d58，和第 4 棒那次调用的入参一致；创建时间和工具执行时间一致）。第 5 棒自己的会话 sess_0d70b75f 是 11-27 16:36:15 建的，不是这两次调用建的，谁建的没查到。
- 另两张表：session_runtime_presence（会话→属主和进程，23 行，现在没有第 4 棒的行）；session_target、session_task_link 都是 0 行，与此无关。
- fire.log 在 12:41 前后被清过（现在 51 行，首行 12:41:33），11-27 的记录没有了。

## C. 一次裁决用了几个请求

第 5 棒裁决 m6：12:35:14 到 12:38:58 共 5 个模型请求（单次输入 158164~171503），含它加做的真实中断和一条补充消息。卡片里记的第 4 棒实测是 3 个。

## D. 第 6 棒自己交棒时的时间线（13:08 补写）
说明：13:05 前后这里曾写「B 节的原因没有复现」，是我把请求开始时间当成了调用生成完的时间，已删掉，以本节为准。
- 13:00:03 relay 跑完（登记簿里第 6 棒的交棒时间）。13:04 查放行名单：没有本棒。
- 改名（本会话改成「接力自动化·第6棒」）：请求 13:00:03→13:01:57；推理段记录 13:00:03→13:00:18；调用 RenameSession：记录 13:00:18，开始执行 13:01:56，结束 13:01:57，completed
- 本会话的模式切换事件：UTC 2026-11-28T05:01:56.724Z（本地 13:01:56） build→yolo，permissionGrant={'interactionId': 'perm_d4311509-b632-45dd-b20e-7161c5c5a139', 'queueItemIds': []}，source=command
- 建第 7 棒：请求 13:01:57→13:02:35；推理段记录 13:01:57→13:02:34；调用 CreateSession：记录 13:02:34，开始执行 13:02:34，结束 13:02:35，completed
- 第 7 棒改名和 adopt：请求 13:02:35→13:04:05；推理段记录 13:02:35→13:04:04；调用 RenameSession：记录 13:04:04，开始执行 13:04:04，结束 13:04:05，completed；调用 Bash：记录 13:04:04，开始执行 13:04:05，结束 13:04:05，completed
- adopt 返回「找不到这个令牌对应的待接力棒」；status 里第 7 棒 sess_87d55db0-75f1-4d29-bc24-6140de446674 已是 active（13:02:40），是它到达时钩子自动登记的，不是故障。
- 对照：第 5 棒的 CreateSession 记录 12:28:37、开始执行 12:29:16（12:29:16.472 它被切模式），之后的调用都立即执行。第 4 棒的两个调用记录 11-27 16:22:14、开始执行 11-28 11:14:29（11:14:29.866 被切模式）。
- 结论：第 4、5、6 棒交棒后的第一次调用都等到一次模式切换事件才执行，B 节的原因成立。第 6 棒从 relay 跑完到改名执行用了 1 分 53 秒（有人在线），第 4 棒没人在线，等了 18 小时 52 分。
