# NOTES·第19棒（2026-11-30 21:01 起）——破坏性命令要问 Eric

## 0. 开工与监管
- 读卡 VERIFY OK（原话 34/34）、登记簿第19棒＝sess_d9cf5dae-ed63-4e3f-a02e-1a105f26add0；开工时线上 md5 与卡片一致（handoff_card.py 185646dc…、handoff_perm.sh ec0f089c…）；AGENTS.md 修改时间 20:53:58 早于本会话，没重读。
- 没做接力监管：卡片第 4 节写明第 18 棒上下文已到顶、第 16 棒两次额度用完，按卡片和 NOTES-leg18 自查（未获监管）。
- 软线、硬线三次比账都判继续（最后一次：继续 2050K／接力 3265K）。

## 1. 查清的事（用量库、日志只读）
- 钩子回 ask，平台认不认：认。11-30 10:32:57 第 13 棒 sess_227a441b（此刻 yolo）：接力钩子记 ask，同一秒桌宠钩子记 ask id=cbab0df9…，命令 195 秒后才执行完。build 会话同理（19:05:59 那条 9 秒）。perm.log 里 ask 决策共 45 条（11-27～11-30 19:51），查的时候其中 23 条的会话是 yolo。
- 以前 ask 为什么到不了 Eric：桌宠钩子按「策略 full」直接放掉。11-30 19:06～19:27 的 18 条 ask 里 18 条同一秒记成 auto-allow(full)。所以桌宠钩子必须一起改。
- 子代理：flash-worker 子代理 21:20:02 跑完 `ls /tmp | head -3`（用量库有工具记录），fire.log 当时的窗口（21:01 起）里没有它的会话号——上级靠放行名单放行时，子代理的工具调用不触发 PreToolUse／PostToolUse 钩子，与第 18 棒 20:48 一致。代理定义 frontmatter（name／description／color／model／thoughtLevel／tools）没有权限模式可设。
- fire.log 只留最近 50 行（session_limit_check.sh 第 26 行），查它要当场查。

## 2. 改了什么（从基线重打 --v22p --v22r --v22q --v22s）
- patch_v22s.py：do_allow 里破坏性命令回 ask；不在放行范围里的会话也回 ask；新函数 emit_permission、新子命令 danger；头注、relay 打印、卡片第 5 节写明「破坏性命令要问 Eric」。
- handoff_perm.v22s.sh：读入钩子输入，粗筛 HINT 命中才调 python；输入由包装脚本转给 python（HANDOFF_ACTOR 照旧带）。
- patch_jarvis_leg19.py → ~/tools/jarvis/hooks/jarvis_perm.py：破坏性命令跳过四处自动放行，清单经 handoff_card.py danger 共用；老测试里「yolo／full → 放行」的例子由 rm -rf 换成 ls -la。新测试 tests/test_perm_danger.py（20 项）。
- splice_test_v22s.py → test_v21.py：T13⑤、T18① 改成 ask；T18 加卡片第 5 节一条；T20 加 ⑩⑪⑫；新增 T22（38 项）。旧版留档 test_v21.py.pre-v22s。

## 3. 测试与上线
- 第一轮 160 过 5 败，都是我的错：包装脚本转发时漏带 HANDOFF_ACTOR；粗筛漏了单横线 -delete 和 JSON 里的 \t；桌宠测试上一步的心跳没清（钩子等满 540 秒，表现为 15 秒超时）。第二轮 164 过 1 败（actor 断言没按日志截到 40 字符写）。第三轮 165 项全绿；桌宠钩子 39＋20 项全绿。
- 21:18:43 上线：handoff_card.py c2240293365e6c9887cb8e696533dfe4、handoff_perm.sh 6bf3989b4867c0e3b2cf4340792dc19f、jarvis_perm.py 8e5a92dbdface53a30a84d8a0602c41c，备份 .bak-20261130-211843；verify OK（34/34）；hook-errors.log 没有新行。上线后本会话的调用照旧放行。记录：deploy-leg19.gate.json、deploy-leg19.facts.json、test.leg19-deploy.out、test.leg19-jarvis.out。

## 4. 文档与记忆（docs_leg19.py，一次写完）
- AGENTS.md：原话存档加 #34；5c④ 破坏性命令改成「要问 Eric」；5c⑥ 上线时间和 md5；贾维斯桌宠一节加一条。备份 接力自动化/.audit/AGENTS.md.pre-leg19-20261130-212049。
- ~/tools/session-protocol/README.md 追加一节。记忆新增 destructive-commands-ask-eric.md（索引已加），进度记忆 relay-automation-v21-progress.md 追加一行。

## 5. 真实记录（脚本从日志数，明细 perm-leg19-live.txt）
- 上线后到 12-01 续做时：接力钩子放行 123 条、破坏性命令回 ask 1 条；桌宠钩子记 danger 1 条、弹出 1 条，点选结果 {'allow': 1}；线上三个文件与上线时一致；hook-errors.log 上线后新增 0 行。
- 这 1 条就是本会话 12-01 10:57:37 写这份笔记的那条命令（会话 d9cf5dae）：heredoc 里的说明文字带了「rm -rf」（「由 rm -rf 换成 ls -la」），命令开头有 cd 所以不做单引号豁免，判成破坏性命令 → 回 ask → 桌宠弹出（ask id=9bd2349c1f05，项目策略 full 没有吞掉它）→ Eric 4 秒后点允许（10:57:41 outcome=allow）→ 命令照常执行。链路是真的通了，但这一条本身是误中：写文档提到这些字样。
- 没有另做「对空目录 rm -rf」的实测。真命令的判法只有沙箱测试覆盖（T22①②、桌宠 20 项）；完全访问对话走新桌宠逻辑这一段只有沙箱测试加历史记录（11-30 10:32 那次，钩子回 ask 后平台确实发起了审批）。

## 6. 没做的／待定
- 子代理那一层：钩子不触发，钩子里拦不了；上级是完全访问时子代理里的破坏性命令照跑不问。代理定义设不了权限模式，要拦只能靠平台。
- 11-26 之前开的、没登记 PreToolUse 钩子的老会话不覆盖。
- 误中已实发一次（12-01 10:57，见第 5 节）：解释器 heredoc 的说明文字里带清单字样就会弹桌宠；内存盘的 diskutil erasevolume 是清单内真命令，照问。
- 可以做的收敛（没做，等 Eric 定）：heredoc 只喂给 python3 -、正文没有 os.system／subprocess／os.popen／eval／exec／__import__ 这类执行调用、heredoc 之外只有 cd 和这一条 python 调用时，把正文当作文字不扫。
- 卡片第 3 节第 4 点（sess_314f33b5 20:48:22 Write 放行后 1 秒桌宠仍收到 ask）：没查。
