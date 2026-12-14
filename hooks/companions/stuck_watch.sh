#!/bin/bash
# 卡死辅助检测（PostToolUse 钩子；2026-12-10，规则体检·第 14 棒；Eric 当次指令：
# 「本地模型遇到困难任务会卡死……卡在一个问题上两次了以后，就自动就是让 GLM 5.3 Flash 呃云端模型来辅助它」）
# 检测逻辑在 stuck_watch.py：同一会话同一工具＋归一化同参数连续失败 2 次 → 注入提醒（读 /flash-assist 照做）。
# 每会话 24h 最多提醒 3 次、隔 10 分钟（预算跨失败轮次保留）；同签名成功清零（其他工具的成功不打断失败链）；判定不出来当没失败（宁可不报，不误报）。
# 方案经 Eric 批准：A 军师＋B 代工混合；钩子只做到「自动发现＋提醒」，跑命令的是会话自己（钩子没有建会话的手）。
# 安全约定：任何异常一律静默 exit 0，绝不阻塞对话。
# 子代理盲区（钩子不在子代理里触发，2026-11-30 实测、12-10 fire.log 复核零条 subagent 记录）：
# 止损纪律写在 qa-reviewer／flash-worker 代理定义里，不靠本钩子。
# 注意：read -d／-t 是 bash 扩展，shebang 用 bash（审核 R-07）；fire.log 截断的临时名带 PID 防并发互踩（审核 R-08）。
STATE="$HOME/.zcode/hooks/.state"
mkdir -p "$STATE" 2>/dev/null
printf '%s\n' "$(date '+%F %T') tag=stuck-watch sid=${CLAUDE_SESSION_ID:-}" >> "$STATE/fire.log" 2>/dev/null
tail -50 "$STATE/fire.log" > "$STATE/fire.log.tmp.$$" 2>/dev/null && mv "$STATE/fire.log.tmp.$$" "$STATE/fire.log" 2>/dev/null
PY="${STUCK_PY:-$(command -v python3 2>/dev/null || echo /usr/bin/python3)}"
IFS= read -r -d '' -t 2 INPUT || true
printf '%s' "$INPUT" | "$PY" "$(dirname "$0")/stuck_watch.py" 2>>"$STATE/stuck_err.log"
exit 0
