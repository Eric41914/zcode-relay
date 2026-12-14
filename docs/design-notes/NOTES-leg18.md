# NOTES·第18棒（2026-11-30 20:17 起）——权限继承、自动接力保留

## 0. 开工与监管
- 读卡 VERIFY OK（原话 28/28）、登记簿第18棒＝sess_d459444a-0bac-4b31-8605-17fd4556e9ec；AGENTS.md 修改时间 19:13:34 早于本会话，没重读。
- 第 1 次报到按卡片第 4 节用 SendToSession 发给第 16 棒（两次都先 sessionNotFound，OpenSession 后 accepted）。裁决：停、方向纠正——m28 第 1 点（不再自动建会话）作废，只留第 2 点（发完报到就停）；先查子代理被问的原因。
- Eric 20:2x 在本会话：自动接力保留，名字、任务、裁决、权限都要遗传（原话已进 AGENTS.md 存档）。
- 第 2 次报到（上线前）→ 裁决：方向正确，可以上线；桌宠策略里 full 的会话算「点过」（第 16 棒按 #27 定的）；破坏性命令这次不动、列为第一条待定；监管额度用完。
- 到硬线 5 次比账都判继续（最后一次：继续 2052K／接力 3205K）。

## 1. 根因（perm-leg18-probe1/2.txt）
- 子代理的平台模式跟着上级「此刻」的模式：上级实时 yolo → 子代理 yolo；上级 build → 子代理 build。棒不问，子代理的模式就是 yolo。
- 真正的漏：系列权限只看「当前这一棒此刻」，点过的事实不往下传。达芬奇API 第 1～13 棒每棒点过一次（13 次）、我的世界物理真实感 点过 4 根，两个系列都还是 build。库里共 122 条点击事件、108 个会话。
- 包装脚本认子代理（ID 含 subagent → parent_id）这一步没漏；子代理套子代理 0 个。

## 2. 补丁（从基线重打 --v22p --v22r --v22q）
- patch_v22r.py：只留「发完报到就停」（首消息第 3 条、卡片第 7 节①②末句、checkin 打印②、rule 打印）。rule 打印的 cut 终点改成落在 granted_sessions 之前，否则会把热修的两个函数冲掉（第一次重打就是这里报错）。
- patch_v22q.py：点过＝user-yolo.txt ∪ 用量库 runtime/permission_full_access 事件行 ∪ 桌宠 policy.json 的 full；系列里任一根棒点过或此刻 yolo → 升（allow 时、relay 时、inherit 子命令）；do_allow 把子代理归到根会话，perm.log 多一列 actor；relay 打印和卡片第 5 节去掉过时的「破坏性命令仍询问」。
- handoff_perm.v22q.sh：多传 HANDOFF_ACTOR。patch_v21.py 加 --v22r --v22q 两个开关（固定顺序 p→r→q，命令行写的顺序不算）。
- 作废留档：patch_v22a.py、splice_test_v22a.py。

## 3. 测试与上线
- test_v21.py 123 项全绿（splice_test_v22q.py、splice_test_v22r.py 改断言、新增 T21 十项）。调试时两次把日志切片切错位，多花了两个请求。
- 真实数据空跑（env-dry-leg18，全指沙箱副本）：perm-leg18-dryrun.txt。
- 20:44:41 上线：handoff_card.py 185646dc1e02c517a2556977a4607c0a、handoff_perm.sh ec0f089c4aa939756504fd25e9eb1c12，备份 .bak-20261130-204441；inherit 实跑：112 个会话记进 user-yolo.txt，达芬奇API、我的世界物理真实感 升 yolo；hook-errors.log 没有新行。
- 本卡 verify 现在 FAIL：我对第 16 棒的两条直接报到被算成用户原话（库 30 条、卡 28 条）。旧版脚本同样 FAIL，不是新脚本的问题。

## 4. 真实子代理验（perm-leg18-realsubagent.txt）
- 测试会话 sess_5ba0d3d8（CreateSession，平台 build）记进 user-yolo.txt 后：它的 Agent、TaskOutput 调用被钩子放行（perm.log 有）。
- 子代理跑 `ls /tmp`：没人问，但钩子没被调用（fire.log 没有子代理会话号）——只读命令不触发审批，验不出东西。
- 子代理跑 `mkdir -p /tmp/leg18-probe-dir`：WaitSessions 返回 needs_attention(approval)，钩子和桌宠日志都没有对应条目，目录没建成 → 子代理里的工具调用不经过接力钩子，审批直接挂起。随后 InterruptSession（applied）、从 user-yolo.txt 删掉、改名「权限验证·临时会话·第18棒（已作废）」、归档。
- 结论：棒放行≠子代理放行。这一层没修好。
- 顺带看到：20:48:22 sess_314f33b5（额度分流方案项目）Write 被钩子放行，1 秒后桌宠收到 ask、Eric 3 秒后点了允许。钩子放行后为什么还有审批没查。

## 5. 文档与记忆（docs_leg18.py，一次写完）
- AGENTS.md：原话存档 7 条、5b、5c④、5c⑤（两处）、5c⑥；README 追加 v2.2 段；记忆新增 subagent-tool-calls-bypass-relay-hook.md、进度文件追加。备份在 接力自动化/.audit/*.pre-leg18-*。

## 6. 没做的／待定
- 子代理那一层：下一步查代理定义里能不能设权限模式、审批钩子（PermissionRequest）对子代理的请求生不生效。
- 破坏性命令不再拦：没有 Eric 原话依据，待他定。
- 生物四单元讲义：没点过，仍是 build（那个项目由桌宠策略放行）。
- 项目级的桌宠策略（projects: full）没算成「点过」，裁决只点了会话级的。
