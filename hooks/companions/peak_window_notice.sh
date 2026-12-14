#!/bin/sh
# 高峰避让提醒（2026-11-24 v1，Eric 原话#12 四项云端设置之一「机械检查用 Flash，不着急的放到 18 点以后，半价」）
# 工作日 14~18 点（云端积分全价时段）每个会话注入一次提醒；周末与高峰外零输出零 AI token。
# 防骚扰：marker=SID，每会话一次。安全约定：任何异常一律静默 exit 0，绝不阻塞对话。
STATE_DIR="$HOME/.zcode/hooks/.state"
SID="${CLAUDE_SESSION_ID:-}"

mkdir -p "$STATE_DIR" 2>/dev/null
[ -n "$SID" ] || exit 0
case "$SID" in *[!A-Za-z0-9_-]*) exit 0 ;; esac

DOW=$(date +%w 2>/dev/null) || exit 0   # 0=周日 1~5=工作日 6=周六
case "$DOW" in ''|*[!0-9]*) exit 0 ;; esac
[ "$DOW" -ge 1 ] && [ "$DOW" -le 5 ] || exit 0

H=$(date +%H 2>/dev/null) || exit 0
case "$H" in
  0[0-9]) H=${H#0} ;;
esac
case "$H" in ''|*[!0-9]*) exit 0 ;; esac
[ "$H" -ge 14 ] && [ "$H" -lt 18 ] || exit 0

MARKER="$STATE_DIR/$SID.peak"
[ -f "$MARKER" ] && exit 0
printf '%s' "$(date '+%F %T')" > "$MARKER" 2>/dev/null || exit 0

printf '{"additionalContext":"【高峰避让】现在是工作日 14~18 点，云端积分全价。非紧急的云端子代理、批量任务推迟到 18 点后（半价）；用户在场的交互工作不受影响。"}'
exit 0
