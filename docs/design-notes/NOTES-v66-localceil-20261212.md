# NOTES v6.6 本地模型物理接力上限（2026-12-12）

**任务**：Eric 指令——桌面替换会话（本地模型）跑到 324K 卡死、没接力也没提示：「不论让模型在干什么，只要该接力的，它就能知道并且接力。」

**死因链**（全部有据）：
1. 会话 173 请求、单次输入 35K→324,360 全部成功（model_usage 实查）；
2. 软接力提醒只在第 109 请求一次（`.limit`=「109 +74.0 SS」），防骚扰（省率没涨 10pp）此后静音；
3. 云端 60 万线对窗口 512K 的本地模型永远够不着；325K 起并发一条卡 202 秒无首 token（ZCode log：`v4 sendQueuedNow preempts active turn`，Eric 发消息顶掉的取消行）。

**改动**（备份 `.bak-v66-localceil-20261212-2320`，注意：复合 cp 只留下了 watch 那份，哨兵/perm 的对照基线用 12-11 备份＋md5 核对）：
- 上限表 `~/.zcode/hooks/local_model_ceilings.txt`：Qwen4=300000、Flash-Next=100000、`*`=120000；只对 provider `local*` 生效。
- `session_limit_check.sh` v6.6：到线每次提醒（无标记无防骚扰）；4/5 接近线按请求数一次（`.ceil`，有信顺延）；relay|soft 判定没变每 30 请求重提。
- `handoff_perm.sh` v2.3：到线 deny 非交接工具（白名单含 handoff_card.py 的 Bash）；子代理按上级用量；工具名解析不出不出决策；留痕截断。
- `session_limit_watch.sh`：到线 macOS 通知（10 分钟冷却）兜底「卡在请求里钩子够不着」。

**测试**：T1–T11、R1–R9 全过（真实卡死会话 324K 重放；伪标记测 30 请求防静音；临时调 400K 测接近线档和有信顺延；子代理父会话 SQL 实查；云端会话零介入）。
**审核**：本地 qa-reviewer 独立审核：P1×2、P2×4 全修；P2-03（rm&&handoff_card.py 绕过）复核不成立——放行后仍落破坏性命令守卫问 Eric；U-01（模型名匹配）由重放证实。
**遗留**：AGENTS.md 第 6 节版本现状 md5 未更新（归接力会话管）；「三项实测 50 万」裁定 vs 300K 全局线冲突待 Eric 摆。完整证据：`~/.zcode/AGENTS.d/EVIDENCE.md`「本地模型物理接力上限」节。

**追加（Eric 2026-12-12：「比较也放进本地模型里……不能受那个防骚扰的那个提醒」）**：v6.6②到线也照跑比账、结果带进提醒；v6.6③本地会话 relay/soft/observe 不走防骚扰、每次都提。实测 T-A/T-B/T-C 全过（本会话已切 Qwen4 163K 做活体用例；卡死会话切回 GLM 做云端回归用例）。哨兵 md5 → `79970fa5b5f1808a431e206a7af4908b`。

**2026-12-13 Eric 裁定「本地模型强制20万必须接力」**：ceilings.txt 的 Qwen4 线和 `*` 默认线改 200000（Flash-Next 窗口 128K、200K 够不着，保留 100000）。改后本会话（Qwen4、185K）当场收到接近线提醒，活体生效。ceilings.txt md5 → `0b6e38d7ed81d573f09778ecdc18cf3b`。
