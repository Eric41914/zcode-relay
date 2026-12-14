#!/bin/sh
# AGENTS.md 热更新提醒（2026-12-03 v4；2026-11-16 v3 额度审计版）：
# - 钩子执行=本地shell+md5，零AI token
# - 出生检查：会话创建时间晚于AGENTS.md最后修改 → 启动即最新版 → 跳过注入
#   （省~8K token冗余Read+历史驻留）
#   2026-12-03 改：会话创建时间取用量库 session.time_created（毫秒）。旧基线是工作区目录的 birth，
#   老工作区的 birth 远早于 AGENTS.md，每个新会话都会被白提醒一次（整份规则约 1.8 万 token）。
#   库里查不到才退回工作区目录 birth，再退回 artifacts 目录；都无→保守注入
# - 版本去重：每版本每会话只注入一次
# - marker写失败→不注入（fail-closed防重复注入烧token），记错误日志
# 安全约定：任何异常一律静默 exit 0，绝不阻塞对话。
AGENTS_MD="$HOME/.zcode/AGENTS.md"
STATE_DIR="$HOME/.zcode/hooks/.state"
DB_FILE="$HOME/.zcode/cli/db/db.sqlite"
SID="${CLAUDE_SESSION_ID:-unknown}"
ERR_LOG="$STATE_DIR/errors.log"

[ -f "$AGENTS_MD" ] || exit 0
HASH=$(md5 -q "$AGENTS_MD" 2>/dev/null) || exit 0
[ -n "$HASH" ] || exit 0

MARKER="$STATE_DIR/$SID.agents_md"
mkdir -p "$STATE_DIR" 2>/dev/null || exit 0

# 已提醒过本版本 → 静默
if [ -f "$MARKER" ] && [ "$(cat "$MARKER" 2>/dev/null)" = "$HASH" ]; then
  exit 0
fi

MD_MTIME=$(stat -f %m "$AGENTS_MD" 2>/dev/null)

# 会话出生时间（主）：用量库 session.time_created，毫秒 → 秒
SESS_BIRTH=""
if [ "$SID" != "unknown" ] && [ -f "$DB_FILE" ]; then
  B=$(sqlite3 "file:$DB_FILE?mode=ro" ".timeout 2000" "SELECT COALESCE(MAX(time_created),0) FROM session WHERE id='$SID'" 2>/dev/null)
  case "$B" in ''|*[!0-9]*|0) ;; *) SESS_BIRTH=$((B/1000)) ;; esac
fi

# 后备：工作区目录 birth，再后备 artifacts 目录 birth
if [ -z "$SESS_BIRTH" ]; then
  WS="${AGENTS_MD_HOOK_TEST_WS:-${ZCODE_PROJECT_DIR:-}}"
  [ -n "$WS" ] && [ -d "$WS" ] && SESS_BIRTH=$(stat -f %B "$WS" 2>/dev/null)
fi
[ -z "$SESS_BIRTH" ] && SESS_BIRTH=$(stat -f %B "$HOME/.zcode/cli/artifacts/$SID" 2>/dev/null)
[ -z "$SESS_BIRTH" ] && SESS_BIRTH="${AGENTS_MD_HOOK_TEST_BIRTH:-}"
if [ -n "$MD_MTIME" ] && [ -n "$SESS_BIRTH" ] && [ "$SESS_BIRTH" -gt "$MD_MTIME" ]; then
  printf '%s' "$HASH" > "$MARKER" 2>/dev/null
  exit 0
fi

# 写marker；写不进去就不注入（防每轮重复注入烧token），记日志
printf '%s' "$HASH" > "$MARKER" 2>/dev/null
if ! [ -f "$MARKER" ] || [ "$(cat "$MARKER" 2>/dev/null)" != "$HASH" ]; then
  echo "$(date '+%F %T') marker-write-fail $SID" >> "$ERR_LOG" 2>/dev/null
  exit 0
fi

printf '{"additionalContext":"【全局规则同步检查】%s 比你启动时加载的版本新。请立即 Read 该文件全文，并从本动作起按最新版执行；Read结果会驻留历史，本提醒每版本每会话只出现一次，不要向用户复述。"}' "$AGENTS_MD"
exit 0
