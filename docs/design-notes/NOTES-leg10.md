# 第 10 棒留下的现场（2026-11-28，会话 sess_cd5cbd17-c93d-4a1b-861c-f00e864a645e）

本棒做到：读完现场、定下「重复」怎么判并通过 m11 裁决、查清裁决门铃排队的实数、写好 A（重复会话叫停）的补丁和测试。线上文件、AGENTS.md、README 都没动。到硬线（20 个请求、单次 155K）接力。

## 一、开工核对
- 读卡 VERIFY OK（原话 13/13）。令牌 399a733a1bcada97 在用量库 session_input 里唯一命中本会话；status 里第 10 棒 active 是本会话。
- 心跳：limit_alive 在前进；fire.log 有本棒的 handoff-perm 行；hook-errors.log 仍是 11-27 00:18 那一行。
- 线上 handoff_card.py md5 209dede384ac024069e63a007c16c4c3（与重打的副本相同）；handoff_hook.sh md5 b43bded0fd5a8fc4ac698002e46d4f9b（与旧副本相同；更早的备份 .bak-20261127-161357 是 2a8eb61b…，不能当基线）。
- AGENTS.md 修改时间 14:39:18 早于本会话建立时间 14:52:30，启动时加载的就是最新版，没有重读。

## 二、新发现：身份阶段头一次调用认不出令牌（查用量库 part 表）
- 第 8、9、10 棒开头都没有「【接力·本会话身份】」那段文字（三个会话前 14 条 part 里一条都没有）。
- 本棒：标记 .legdone 写于 14:52:30；会话行 14:52:30.709，首条消息 14:52:30.879，钩子注入的文字 14:52:31.011；登记簿里本棒 started 14:52:39（第 9 棒 adopt 做的，不是钩子）。
- 也就是 do_hook 在 UserPromptSubmit 那一刻跑了、没取到令牌、却把标记写了，后面再也不进身份阶段。原因没有完全查清：最可能是那一刻消息还没入库（first_user_texts 为空），stdin 入参里也没取到令牌（钩子入参里有没有 prompt 没查到证据）。
- 影响：照原来的代码加「重复会话叫停」，叫停文字同样送不到。所以加了「库里还没有这个会话的任何消息就不写标记、下一次钩子事件重查」。
- 以前记的「adopt 报找不到令牌＝已被自动登记」应是 do_allow（PreToolUse）登记的，它读的是已入库的消息；不是 do_hook。

## 三、「重复」怎么判（m11 裁决：方向正确）
1. 令牌和棒的对应关系在承接后留得住：bind 把承接时的令牌写进 leg 的 bound_token（token 字段照旧清空，待接力的各处查找都不变）。
2. hook 身份阶段（标记还不存在时）：本会话不是任何棒、首条用户消息带令牌、令牌对应的棒已被别的会话承接（登记簿里该棒有 session 且不是本会话、状态不是 pending）→ 注入叫停文字；这一次不再附带「接力待补建」提醒；标记照写（只叫停一次）。叫停之后的下一次钩子事件恢复普通提醒（那时它已停手，不会再有事件，除非用户又发消息）。
3. 不叫停：没带令牌；令牌对应的棒还在待接力（不管谁在占位，走原来的 bind_by_token 或代建提醒）；占位者是本会话；令牌对不上任何棒；本会话本来就是登记簿里的棒（真棒、旧棒）。
4. 「带令牌」只认本会话首条用户消息里「【接力令】token=」这一种写法（最早一条、synthetic 不是 1 的用户消息）；钩子送来的文字（代建提醒里带 --token）、工具输出里的令牌都不算。bind_by_token 没动：它登记时仍看钩子入参，用户把接力令贴进某个对话时靠它承接。
5. 上线前承接的棒令牌已被清掉（11-28 15:00 查：登记簿里没有一根棒带 bound_token）：登记簿里查不到这个令牌时，再查用量库 session_input 里带「【接力令】token=同一个令牌」的别的会话，那个会话在登记簿里是某根棒才算已被承接。表很小（6304 行、payload 合计 8.7MB），只在带令牌的新会话身上跑一次。
6. 没查到不写标记：会话在用量库里一条消息都没有（新会话头一次钩子调用常早于消息写库）→ 不写标记、不出声，下一次钩子事件重查。
7. handoff_hook.sh 改一处：标记不在就调 hook。原条件还要求登记簿里有待接力的棒或本会话；重复会话到达时那根棒已被承接，不会调。哨兵 session_limit_check.sh 不动（重复会话是新建的，带的是 handoff_hook.sh）。
8. 叫停文字：不读卡片、不校验、不调任何工具、不改文件、不发消息；只向用户报一行（是哪根棒的重复会话、真棒是谁）；结束本回合；等旧棒或用户处理，不自己改名、归档。

没查清、没做的：钩子入参里到底有没有 prompt（决定叫停能不能在 UserPromptSubmit 那一次就送到，还是要等第一次工具调用之后）；要不要在 do_allow 里对重复会话直接 deny（硬拦，但要改 handoff_perm.sh 的快路径，这次不做）。

## 四、到线前写好的三样（都在本目录；只跑过一遍，结果在第九节）
- patch_v21.py 末尾「v2.1.2」一段，每处 rep 断言恰好一次：
  - 3.1 bind 留 bound_token；
  - 3.2 新函数 first_user_message(con, sid) → (有没有, 文本)、taken_leg(reg, con, tok, sid)，插在 list_projects 之前；
  - 3.3 do_hook 身份阶段按第三节 2～6 条改，标记改成 `if marker and (has or info)` 才写，代建提醒改成 `if marker and not dup`；
  - 3.4 do_hook 头注、脚本头注各补一段。
- patch_hook_sh.py：`python3 patch_hook_sh.py 源 目标`，基线＝线上 handoff_hook.sh；两处替换（头注①、调用条件改成标记不在就 NEED=1）。
- patch_test_t15.py：给 test_v21.py 加 T15（在 def t_regress(): 前插入函数，在 main 里加一行调用）；重复运行提示已加过。七组：①已承接→叫停、不附带代建提醒、标记已写、只叫停一次；②上线前承接→查用量库照样叫停；③待接力（没人占位／别的会话占位／本会话占位）→不叫停、登记为本会话、bound_token 留令牌；④没带令牌、真棒、旧棒→不叫停；⑤钩子送来的文字里有令牌→不叫停；⑥库里没有消息→不出声不写标记；⑦handoff_hook.sh 隔离测试（假 HOME，标记不在就调 hook；标记已在零输出）。
- B（裁决送达加固）的代码没写。

## 五、夹具和实数
- 重复会话 DUP＝sess_8e7506e5-128b-42f9-960b-367d0b998c28、第 8 棒真棒 REAL8＝sess_51bde8ad-1023-4e46-a565-16ada556c84d：首条用户消息带同一个令牌 21a620748c7cb5d6，session_input 里也是字面的「【接力令】token=21a620748c7cb5d6」。
- 旧棒 OLD7＝sess_87d55db0-75f1-4d29-bc24-6140de446674（首条消息令牌 b38667db4ff53d26）；ME 首条消息令牌 c41b7e50c3383ded；L1 首条消息没令牌。
- session_input 共 6304 行、payload 合计 8.7MB（11-28 14:56），kind 只有 sendText（5665）和 backgroundNotification（645）。
- 真实首条消息的 sequence 最小、synthetic 为空；钩子和环境插入的都是 synthetic=1。

## 六、m11 裁决原文（第 9 棒 → 本棒，2026-11-28 15:00:50）
> 方向正确，按此继续，另加五点：①「带令牌」只认本会话首条用户消息里「【接力令】token=」这一种格式，钩子注入的文字（代建提醒里带 --token）和工具输出里的令牌都不算；加两条测试：只收到过代建提醒的会话不被叫停，登记簿里的棒（旧棒）不被叫停。②handoff_hook.sh 也走补丁脚本＋隔离测试，上线后在真实事件里看到它触发才算。③停手文字写明「等旧棒或用户处理，不自己改名、归档」。④真实验证跑不到的那条路（上线前承接的令牌走用量库／上线后承接的走 bound_token）如实写只有沙箱测试。⑤AGENTS.md 5c③ 放到最后、一次 Edit，改完照旧核对落盘和钩子；汇报里写明会再触发一轮重读。比账照 5a 自己定。

## 七、裁决门铃排队：实数与补法（Eric 本棒新提）
Eric 原话（11-28 15:05 前后）：呃，然后就是旧对话的裁决信息，呃，就是有的时候还是会因为新对话正在思考中而被挡在外头这个问题。

查法：本目录 maildelay.py（只读），`python3 maildelay.py 30`；每条门铃给出排队秒数（门铃进入收件会话上下文的时刻减发出时刻）、库里 delivery、发信的旧棒在发信前 6 分钟调过哪些会话工具。

今天的裁决门铃 14 次（12:38～15:07）：
- 14:27（v2.1.1 上线）之前 9 次：排队 104、121、191、142、632 秒的 5 次，库里 delivery 都是 queue，旧棒发信前 6 分钟的会话工具序列都是「ListSessions SendToSession」——没调中断（那时的 rule 打印指向 ListSessions，它没有 executionId）。另 4 次 0 秒是新棒本来就空闲（12:38:58 那次是第 5、6 棒的实测，走了中断）。
- 14:27 之后 5 次：全部 0 秒、delivery=startNow。14:40:31 那次是 WaitSessions → InterruptSession（返回 applied，14:40:28）→ SendToSession；15:07:52 那次也调了 InterruptSession（15:07:45），返回值没看；其余 3 次 WaitSessions 返回 completed、没中断。
- 旧棒的这些工具调用从调用到出结果 0.4～1.3 秒，没有卡审批（build 链的旧棒 sess_223c89a9、sess_8ef56587 也一样）。
- 监管请求门铃（新棒→旧棒）今天 12 次：11 次 0～3 秒，1 次 294 秒（12:54:11 → sess_04173a8d，旧棒当时在忙）。

结论：Eric 看到的被挡，数据上是 14:27 之前那 5 次；14:27 之后到现在没有再出现。但现在的 rule 打印还留着三个口子：
1. 打印第②步写「返回 status=running 且带 executionId → InterruptSession」，实测正忙返回的是 `"status":"timed_out"`、operations 里带 executionId（12:36:44、14:40:24），空闲返回 completed。照字面读会把 timed_out 当成没在跑、跳过中断。真实裁决里读对是靠旧棒自己领会。
2. InterruptSession 返回 rejected（guard.stopTargetChanged：12:34:08 测试里连出两次，executionId 变了）→ 打印让跳过中断、照发门铃 → 新棒若已换新一轮，门铃落进 queue。
3. 查库取 commandId 的前提是「新棒这一轮由一条已送入的输入启动」。被后台任务、通知之类唤醒的那一轮可能没有对上的输入（没查到实例），这时拿不到 executionId、中断不了，只能等哨兵在下一次工具调用结束时代为投递。

补法（待做，先向第 10 棒 checkin）：
a. 打印改成实测值：timed_out 且带 executionId＝正忙；completed＝空闲。
b. 发完门铃看 SendToSession 返回里的 delivery（本棒 14:58:04 发监管请求时返回 "delivery":"start_now"）：start_now＝已开新回合；是排队（库里记作 queue）→ 再跑一遍①②一次，让排队中的门铃立刻开跑。动手前先确认排队时返回的字样。
c. 查有没有第 3 条那种唤醒；有就如实写挡不住。
d. 同步改 test_v21.py 的 T9 断言、卡片第 7 节②、首消息、AGENTS.md 5c⑤。

## 八、下一棒的命令
```sh
cd /Users/a123/.zcode/workspace/60fce380-dc02-4f65-a8c2-73fd62fd85e6/接力自动化/work/scratch/v21
python3 patch_test_t15.py                                   # 已跑过一次；再跑会提示已加过
cp -p ~/.zcode/hooks/handoff_hook.sh handoff_hook.sh.v211 && python3 patch_hook_sh.py handoff_hook.sh.v211 handoff_hook.sh
B=$HOME/.zcode/hooks/handoff_card.py.bak-20261127-161357
python3 patch_v21.py "$B" handoff_card.py && python3 patch_v21.py "$B" handoff_card.py.date --with-date-head
md5 -q handoff_card.py handoff_card.py.date handoff_hook.sh
python3 test_v21.py handoff_card.py.date > test.leg10.out 2>&1; grep -n 'FAIL\|Traceback\|全部通过\|失败' test.leg10.out
```
不绿先分清是产品还是断言（✗ 先看产品）。原 64 项不许掉。全绿后：重打结果与跑过测试的副本比 md5→先备份再替换线上两个文件→重写放行名单（`python3 -c "import sys; sys.path.insert(0, '$HOME/.zcode/hooks'); import handoff_card as h; h.rewrite_allow(h.load_reg())"`）→在本会话真实的工具调用里看到 fire.log 有 tag=handoff-detect 的新行。

## 九、首跑结果
（第八节的命令第 10 棒到线前跑过一遍，结果由脚本追加在下面）

```
时间 11-28 15:17
md5（plain / date / hook.sh）：9ca5d2aece7029e81341146515153c12 b516ff16a517bf115e0724806be75646 665bd42f5ed72e5779b894375bd2657a 
通过 28 项
36:  FAIL 第 2 棒 adopt 后占位清空
39:       | [stderr] Traceback (most recent call last):
59:  FAIL 第 2 棒再 relay：项目和工作区都沿用，交第 3 棒
63:Traceback (most recent call last):
```
第 10 棒接力时补记：首跑失败的原因在 bind——它的参数名是 leg，补丁里写成了 lg（照源码看是 NameError，异常那一行没打印出来）。T6 的 adopt 因此失败，后面 relay 报「这是本任务第一次接力：请用 --series-name」是连带现象（会话没登记成棒）。patch_v21.py 里那一处已改成 leg.get("token")，改完没有重跑，T6 以后各组（含 T15）都还没跑到。下一棒先按第八节重打副本重跑，再看结果。
