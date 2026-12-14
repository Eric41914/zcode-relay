#!/bin/sh
# 接力检测（UserPromptSubmit＋PostToolUse 钩子；2026-11-26 v6 接力自动化；同日加信箱）
# 按系列登记簿（~/.zcode/handoff/series.json）检测，不按"本工作区根目录有没有 HANDOFF.md"
#（手开的新对话落在别的 draft 工作区，按文件检测会落空——2026-11-26 实锤根因）：
#   ① 新棒的首条消息带接力令 → 自动登记并注入本会话ID（只注入一次）；令牌已被别的会话承接 → 重复会话，叫停（2026-11-28 v2.1.2）
#   ② 有待接力的棒（没人在占位建）→ 请本会话代建，每个会话每根棒只提醒一次（2026-11-27 v2.1，取代「新开对话说继续」）
#   ③ 信箱：本会话有未读信（unread/<会话ID> 存在）→ 随时注入。收件人正忙也能在下一次工具调用后拿到，
#      不靠跨会话消息排队（发给正忙会话的消息平均排队 17.5 分钟、最长 21.8 小时——2026-11-26 数据库实锤）
# 与本会话无关、或该做的都做过 → 零输出退出，零AI token。
# 安全约定：任何异常一律静默 exit 0，绝不阻塞对话。
SID="${CLAUDE_SESSION_ID:-}"
H="$HOME/.zcode/handoff"
REG="${HANDOFF_REGISTRY:-$H/series.json}"
UNR="${HANDOFF_UNREAD_DIR:-$H/unread}"
STATE="$HOME/.zcode/hooks/.state"
[ -n "$SID" ] || exit 0
case "$SID" in *[!A-Za-z0-9_-]*) exit 0 ;; esac
case "$SID" in *subagent*) exit 0 ;; esac
[ -s "$REG" ] || exit 0
# 自检留痕（平时不写）：有未读标记却没走到投递，就把现场记下来
[ -e "$H/unread/$SID" ] && echo "$(date '+%F %T') enter sid=$SID HOME=$HOME UNR=$UNR" >> "$H/hook-errors.log" 2>/dev/null
NEED=0
[ -e "$UNR/$SID" ] && NEED=1
if [ "$NEED" -eq 0 ] && [ ! -f "$STATE/$SID.legdone" ]; then
  NEED=1   # v2.1.2（2026-11-28）：标记不在＝身份还没认过，一律调 hook（认令牌登记；或叫停带着已被承接令牌的重复会话——那时那根棒已不在待接力）
fi
if [ "$NEED" -eq 0 ]; then
  [ -e "$H/unread/$SID" ] && echo "$(date '+%F %T') ANOMALY 未读标记在却 NEED=0 sid=$SID UNR=$UNR REG=$REG" >> "$H/hook-errors.log" 2>/dev/null
  exit 0
fi
printf '%s\n' "$(date '+%F %T') tag=handoff-detect sid=$SID" >> "$STATE/fire.log" 2>/dev/null
"${HANDOFF_PY:-$(command -v python3 2>/dev/null || echo /usr/bin/python3)}" "$HOME/.zcode/hooks/handoff_card.py" hook --session "$SID" --marker "$STATE/$SID.legdone" 2>>"$H/hook-errors.log"
exit 0
