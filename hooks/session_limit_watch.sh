#!/bin/sh
# 无人值守会话用量哨兵（launchd每10分钟跑一次，2026-11-16）
# 扫描最近15分钟有请求的会话，超阈值（80请求/单次600K）且1小时内未通知过 → macOS通知
# 覆盖UserPromptSubmit钩子够不着的场景：闲时任务/cron等无人值守运行
# 零AI token；任何异常静默退出。
DB="$HOME/.zcode/cli/db/db.sqlite"
STATE_DIR="$HOME/.zcode/hooks/.state"
REQ_LIMIT=80
TOKEN_LIMIT=600000

[ -f "$DB" ] || exit 0
mkdir -p "$STATE_DIR" 2>/dev/null || exit 0

# 清理过期标记：limit标记7天，通知冷却1天（v6.6 加 .ceil／.ceiled：接近线和到线通知的冷却标记）
find "$STATE_DIR" -name '*.limit' -mtime +7 -delete 2>/dev/null
find "$STATE_DIR" -name '*.ceil' -mtime +7 -delete 2>/dev/null
find "$STATE_DIR" -name '*.ceiled' -mtime +1 -delete 2>/dev/null
find "$STATE_DIR" -name '*.notify' -mtime +1 -delete 2>/dev/null

sqlite3 "$DB" ".timeout 2000" "SELECT m.session_id || '|' || COALESCE(s.title,'?') || '|' ||
  (SELECT COUNT(*) FROM model_usage m2 WHERE m2.session_id=m.session_id) || '|' ||
  COALESCE((SELECT input_tokens FROM model_usage m3 WHERE m3.session_id=m.session_id AND m3.input_tokens>0 ORDER BY m3.started_at DESC LIMIT 1),0) || '|' ||
  COALESCE((SELECT provider_id || ' ' || model_id FROM model_usage m4 WHERE m4.session_id=m.session_id AND m4.input_tokens>0 ORDER BY m4.started_at DESC LIMIT 1),'')
FROM model_usage m JOIN session s ON s.id=m.session_id
WHERE m.started_at >= (CAST(strftime('%s','now') AS INTEGER)-900)*1000
GROUP BY m.session_id;" 2>/dev/null | while IFS='|' read -r sid title cnt last_in provmodel; do
  case "$cnt" in ''|*[!0-9]*) continue ;; esac
  case "$last_in" in ''|*[!0-9]*) last_in=0 ;; esac

  # v6.6 本地模型物理上限档（2026-12-12）：到线就通知（10 分钟冷却＋声音）。模型请求卡在 prefill 里时钩子不会触发，
  #   这个 10 分钟一班的无人值守哨兵是「模型卡死但提醒送不进去」时的兜底，通知 Eric 人工看一眼。
  CEIL=""
  case "$provmodel" in
    local*)
      CEIL=$(awk -v m="${provmodel#* }" '$1==m && $2 ~ /^[0-9]+$/ {print $2; exit}' "$HOME/.zcode/hooks/local_model_ceilings.txt" 2>/dev/null)
      [ -n "$CEIL" ] || CEIL=$(awk -v m='*' '$1==m && $2 ~ /^[0-9]+$/ {print $2; exit}' "$HOME/.zcode/hooks/local_model_ceilings.txt" 2>/dev/null)
      case "$CEIL" in ''|*[!0-9]*) CEIL="" ;; esac ;;
  esac
  if [ -n "$CEIL" ] && [ "$last_in" -ge "$CEIL" ]; then
    NK="$STATE_DIR/$sid.ceiled"
    [ -f "$NK" ] && [ -n "$(find "$NK" -mmin -10 2>/dev/null)" ] && continue
    touch "$NK" 2>/dev/null
    SAFE_TITLE=$(printf '%s' "$title" | sed 's/["\\]//g' | cut -c1-24)
    osascript -e "display notification \"${SAFE_TITLE}（单次$((last_in/1000))K 已到本地模型上限 $((CEIL/1000))K）——模型应已收到强制接力提醒，几分钟无进展请人工看一眼\" with title \"ZCode本地模型哨兵\" sound name \"Basso\"" 2>/dev/null
    continue
  fi
  { [ "$cnt" -ge "$REQ_LIMIT" ] || [ "$last_in" -ge "$TOKEN_LIMIT" ]; } || continue
  NK="$STATE_DIR/$sid.notify"
  # 二档升级（2026-11-17）：≥120请求(1.5×阈值)→带声音+10分钟冷却，防无人值守整夜烧；一档照旧静默60分钟冷却
  CD=60; SND=""
  [ "$cnt" -ge 120 ] && { CD=10; SND=' sound name "Basso"'; }
  NK="$STATE_DIR/$sid.notify"
  [ -f "$NK" ] && [ -n "$(find "$NK" -mmin -"$CD" 2>/dev/null)" ] && continue
  touch "$NK" 2>/dev/null
  SAFE_TITLE=$(printf '%s' "$title" | sed 's/["\\]//g' | cut -c1-24)
  osascript -e "display notification \"${SAFE_TITLE}（${cnt}请求·单次$((last_in/1000))K）超阈值，建议暂停接力换新会话\" with title \"ZCode用量哨兵\"${SND}" 2>/dev/null
done
exit 0
