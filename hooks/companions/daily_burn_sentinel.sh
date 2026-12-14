#!/bin/sh
# 日烧哨兵（2026-11-16 v1）：按本地db日用量对周额度配速告警
# 标定：2026-11-16实测8.04亿=周额度一半 → 周额度≈16亿（额度变了改下面三个阈值）
# 阈值：4亿=日配速警告 / 8亿=半周警报 / 12亿=收工强警（按此节奏3天烧穿周额度）
# 防骚扰：每日每档只注入一次（marker=日期+档位，跨会话共享）；未触发零输出零AI token
# 口径：computed_total_tokens 本地计数，2026-11-16与官方额度表盘1:1吻合（8.04亿=一半）
# 安全约定：任何异常一律静默 exit 0，绝不阻塞对话。
DB="$HOME/.zcode/cli/db/db.sqlite"
STATE_DIR="$HOME/.zcode/hooks/.state"
L1=400000000; L2=800000000; L3=1200000000

[ -f "$DB" ] || exit 0
mkdir -p "$STATE_DIR" 2>/dev/null
EPOCH_TODAY=$(date -v0H -v0M -v0S +%s)000
TOTAL=$(sqlite3 "$DB" ".timeout 2000" "SELECT COALESCE(SUM(computed_total_tokens),0) FROM model_usage WHERE started_at>=$EPOCH_TODAY AND status='completed';" 2>/dev/null) || exit 0
case "$TOTAL" in ''|*[!0-9]*) exit 0 ;; esac

LEVEL=0
[ "$TOTAL" -ge "$L1" ] && LEVEL=1
[ "$TOTAL" -ge "$L2" ] && LEVEL=2
[ "$TOTAL" -ge "$L3" ] && LEVEL=3
[ "$LEVEL" -gt 0 ] || exit 0

MARKER="$STATE_DIR/daily_burn.$(date '+%F').lv$LEVEL"
[ -f "$MARKER" ] && exit 0
printf '%s' "$TOTAL" > "$MARKER" 2>/dev/null || exit 0

W=$((TOTAL / 100000000)); T=$(((TOTAL % 100000000) / 10000000))
case "$LEVEL" in
 1) MSG="今日已烧 ${W}.${T} 亿（≈周额度16亿的25%）。按此节奏4天见底。建议：今天剩余的可推迟大批量（章节生成/批量渲染审核）转闲时任务（OffPeakCreate，不占周额度），用户在场的交互工作继续。" ;;
 2) MSG="今日已烧 ${W}.${T} 亿＝周额度一半。按此节奏3天烧穿本周额度。强烈建议：可推迟任务全部转闲时；主线只留用户在场交互；子代理派发必须带≤15次工具预算。" ;;
 3) MSG="今日已烧 ${W}.${T} 亿＝周额度75%。建议当天收工或只跑闲时任务；交互任务仅限用户明确要求。" ;;
esac
printf '{"additionalContext":"【日烧哨兵】%s（本地db口径。不要向用户复述机制，直接按建议执行，或一句话转达数字与建议。）"}' "$MSG"
exit 0
