# NOTES·第16棒（2026-11-30 18:32 起）——权限问题

## 0. 开工与监管
- 读卡、VERIFY OK（原话 21/21）、登记簿第16棒＝本会话 sess_a706ea89-2afa-43d4-98ef-645fc7d00b45；线上 md5 与卡片一致（handoff_card.py 36da3773c61449b95e682c02ff1508a2、handoff_hook.sh 665bd42f5ed72e5779b894375bd2657a）。
- 18:34 第 1 次报到（m23）；18:34:56 裁决 m24 方向正确：只读查清后直接做第 3 节第 2 步，第 4 步无论成败都做，替换线上文件前用第 2 次报到报一次；DANGER 只查清留证据不改。
- AGENTS.md 修改时间 17:46:30，早于本会话建立（18:32:17），没重读。

## 1. 根因三查清（没改，证据 perm-leg16-danger.md）
两次 ask 都命中 DANGER 第 9 条 `\bmkfs(\.[a-z]+)?\b|\bdd\s+if=|\bdiskutil\s+(erase|partition|zero|secureErase)`，命中的字是「diskutil erase」：
- 07:46:25（part_mx2hmzgo）：真实命令 `diskutil erasevolume MS-DOS T9EJECTTEST $DEV`，对象是同一命令刚用 `hdiutil attach -nomount ram://` 建的内存盘。规则命中属实（erasevolume 是抹卷命令），只是这次目标无害。
- 10:32:57（part_mx2nl59u）：误中。命令是 python3 的带引号 heredoc（`<<'PY'`），里面是写 markdown 的 Python 字符串，文本里出现「`diskutil erasevolume MS-DOS T9EJECTTEST`」。EVALERS 因开头的 `cd` 和 `$(` 命中所以不做单引号豁免；字符串用的是双引号和反引号，本来也豁免不到。
- perm.log 全量：decision=ask 共 24 条（11-27 2 条、11-28 14 条、11-29 6 条、11-30 2 条）。前 22 条没逐条对原文，前缀看多是 rm -rf / 真实命令。

## 2. mode 存在哪（纠正卡片第 1 节的说法）
- 实时值在 `session_entry` 里 type=runtime/execution_state 那行的 data.mode；`session.permission` 是建会话时的值，Eric 手动切换后**不变**（三个切换样本 permission 都还是 build）。
- 全库（session.permission 的 mode，execution_state 的 mode → 会话数）：yolo/yolo 2579、build/yolo 137、build/build 57、build/guarded 2。permission=yolo 的是用户自己开的会话和子代理；permission=build 的 196 个是 CreateSession 建的。
- 手动切换时还会新增一条 session_entry，type=runtime/permission_full_access，id=`<会话ID>:permission-full-access:<interactionId>`，内容是事件 session_mode_changed（payload：mode、planEnabled、previousMode、previousPlanEnabled、source:"command"、permissionGrant）。
- `handoff_card.py` 的 `session_mode()` 读的是 `session.permission` → 手动切过的会话读出来仍是 build。第 4 步「读当前棒的实际 mode」要改成读 execution_state。

## 3. 测试会话 sess_42da6571-3ba8-4c2c-bdd5-ddae23f4fc0d
- 建于 11-30 18:31:15（卡片写 18:4x，不对）；title「权限模式验证测试会话」；session.permission={"mode":"build"}；execution_state={"mode":"build","planEnabled":false}；model_usage 2 行都是 build；runtime 还驻留（session_runtime_presence 有它，owner 38287）。
- 本会话（第16棒）同样：permission=build、execution_state=build、model_usage 11 行都是 build，靠放行名单放行（perm.log 里本会话的调用都是 allow）。

## 4. 第 3 节第 2 步：往库里写 mode 的验证（没生效，已原样写回）
- 脚本 setmode_test.py（save/apply/check/restore），原值在 perm-leg16-testsession-orig.json，经过在 perm-leg16-testsession-log.txt。
- 18:39:56 把测试会话两处改成 yolo（session.permission、runtime/execution_state 都写成功）；18:40:17 给它发一条不调工具的消息，model_usage.mode 仍是 **build** → 驻留中的会话用的是内存里的 mode，库里改了不算。18:45:49 原样写回（两处都是 build，time_updated 也写回原值）。
- 也不存在别的路（查程序包 zcode.cjs，探针输出 perm-leg16-probe1~6.txt）：
  - 给代理用的 app-control 命令只有 11 个（ReadSession、CreateSession、ForkSession、SendToSession、WaitSessions、InterruptSession、RenameSession、ListProjects、OpenSession、SetSessionArchived、SetSessionPinned），没有改 mode 的；
  - PermissionRequest 钩子的 decision 只有 allow（可带 permissionUpdates/addRules 规则）或 deny；PreToolUse 钩子只有 allow/ask/deny；
  - 运行时切到 yolo 只有一条路：用户在权限提示里点「完全访问」（事件 source=command，带 permissionGrant）。
  - 所以第 3 节第 3 步的 setmode 子命令不做。
- 没验证的：App 重启后各会话的 mode 从哪一行恢复（App 进程 38287 是 11-25 17:40 起的，没重启过；session.permission 还停在 build）。11-27 以来用量库里没有任何会话从 yolo 变回 build（0 个）。

## 5. 根因三补充（两次 ask 的实际代价）
- 07:46:25 那次：工具调用 07:46:25 建、10:29:54 才完成，等了 9809 秒（2 小时 43 分）；10:29:39 Eric 在权限提示里点了「完全访问」（事件里 previousMode=yolo，本来就已经是 yolo）→ 说明 DANGER 守卫的 ask 在平台 yolo 模式下照样生效。
- 10:32:57 那次：10:36:12 完成，等了 195 秒。
- 守卫没改，交 Eric 定。

## 7. 进度（第 4 步做完，闸门已过，等第 2 次裁决后替换线上文件）
- preE-leg16/：改前的 patch_v21.py、test_v21.py、handoff_card.py、handoff_card.py.date、deploy_leg15b.py。
- patch_v21.py 末尾加 v2.1.5 一段（6 处替换，每处恰好一次）：头注；`session_mode()` 先读 session_entry 的 runtime/execution_state、没有再退回 session.permission；`do_relay` 里 `up=[]`、系列 mode≠yolo 且本棒实时 mode=yolo 就升（记 `s["mode_upgraded"]={from,at,leg,session}`）、存盘后多打印一行「系列权限：X→yolo」；`generate_card` 在算体量前给第 5 节加一条升级决策（登记簿里有 mode_upgraded 就加，已有的不重复）。
- 从基线（handoff_card.py.bak-20261127-161357）重打：不带日期头 70fc727fb2440a43085bea70d490b943（1549 行），带日期头 13e74d543ca56d6e50fad794a4631704；patch_v21.py 61965b9fb4d74bcc1831135a2b2f3954，test_v21.py ea8d9b6c087c5fd61cad6f805da720d6。
- test_v21.py：新增 T18（t_mode_upgrade，假 HOME 用量库六张表）11 项，全套 99 项全绿（test.leg16.out、test.leg16-deploy.out）。
- deploy_leg16.py（照 deploy_leg15b.py 改常量：OLD_LIVE=36da3773…、N_MIN=99、.new3、leg16 的文件名）；gate 已过，没替换。替换时跑 `deploy` 再跑 `check`。
- 新副本对真实数据：`status`、`verify`（本卡 VERIFY OK）、`cost` 正常；全库根会话新旧读法不同的 139 个＝build→yolo 137、build→guarded 2，没有 yolo 变 build 的。活动系列里现在是「系列 build、本棒实时 yolo」的有：达芬奇API 第 16 棒、四模型额度配比 第 2 棒、我的世界物理真实感 第 4 棒——它们下次接力时会被升级（这一步没在真实接力里跑过）。
- 第 2 次报到 m25 已写（18:5x）；替换前等裁决。
- 比账：35 个请求时继续 2984K／接力 3481K；45 个请求时继续 3012K／接力 3504K（剩 14）；剩 12 时继续 2594K／接力 3300K；都判继续。
- `session_mode()` 改成读实时值：session_entry 里 runtime/execution_state 的 data.mode，没有这张表或这行再退回 session.permission。
- `do_relay`：系列 mode 不是 yolo 而本棒实时 mode 是 yolo → 系列 mode 升成 yolo（只升不降），记 s["mode_upgraded"]={from,at,leg,session}；update_registry 存盘时自动重写放行名单；卡片第 5 节加一条决策「系列权限由 X 升为 yolo｜依据：第 n 棒会话 … 的实际权限模式是 yolo（Eric 手动切换）」。
- 改 patch_v21.py（末尾加 v2.1.5 一段）→ 从基线重打 → test_v21.py 加测试全绿 → 第 2 次报到 → 对线上 md5 → 备份替换（照 deploy_leg15b.py 写 deploy_leg16.py）。
- 不做 hook 路径的即时升级：Eric 手动切成 yolo 的棒平台自己就不再问了，卡住只发生在下一棒建出来之后，接力时升级就够了。

## 8. 上线与收尾（2026-11-30 19:13）
- 19:08:16 替换线上 handoff_card.py：md5 70fc727fb2440a43085bea70d490b943，备份 ~/.zcode/hooks/handoff_card.py.bak-20261130-190816（旧 36da3773…）；闸门＝线上仍是 v2.1.4＋重打结果与测过的副本相同＋99 项全绿。新脚本 status、本卡 verify 都过，hook-errors.log 上线后 0 行新；经过在 deploy-leg16.gate.json、deploy-leg16.facts.json。
- 裁决 m26（19:07:48）：方向正确，六点照办。
- 真实数据核（线上脚本）：活动系列里「系列 build、当前棒实时 yolo」的＝达芬奇API 第 16 棒、四模型额度配比 第 2 棒、我的世界物理真实感 第 4 棒，下次 relay 会升级；升级这一步没在真实接力里跑过。
- CreateSession 的模式来源（查程序包，3 次工具调用）：会话落盘写的是 permission:{mode:this.config.mode??"build"}；app-control 的 createSession 入参没有 mode 字段，处理函数里不读配置项或项目设置。没有可改的键。探针输出 perm-leg16-probe7.txt、probe8.txt。
- Eric 19:0x 在本会话说：变成自主模式也行，别挑最烂的。之后又试了两条路，都不行：测试会话发 `/mode yolo`（SendToSession）→ 被当成普通消息到模型手里，模式没变；写库后归档再恢复 → 19:05:13 的请求仍按 build 跑。测试会话已原样写回。ForkSession：对已归档会话的第一条消息报 Stable fork message was not found，对自己正在跑的会话报 App control failed——fork 出的会话是否继承模式仍未知。
- 文档：AGENTS.md（5c④、5c⑥ 版本句、原话存档加 11-30 那条）、README、记忆两个文件和索引，由 docs_leg16.py 一次写入；改前备份在 接力自动化/.audit/*.pre-leg16-20261130-191334。
