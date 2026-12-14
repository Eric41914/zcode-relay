#!/bin/sh
# 接力权限继承（PreToolUse 钩子；2026-11-26 v6；Eric 选定「继承＋拦危险命令」）
# 背景：CreateSession 建出的会话平台固定 build 模式，session.permission 一直是 build；它的子代理也按这个值建成 build。
# v2.2 权限热修（2026-11-30，第 17 棒；Eric 原话：「我他妈的要的效果是权限继承」）：
#   ① 系列是 yolo → 首棒也算（原来只从第 2 棒起），它的子代理跟着放行；
#   ② Eric 在任一棒里点了「完全访问」→ 当场把系列升成 yolo（原来要等下一次接力），并把这个会话记进 user-yolo.txt
#      （平台的切换只留在内存里：11-30 实测三个会话点过，之后两个的 execution_state 那行没了、退回变更前确认；记录不退）；
#   ③ 子代理一律来问一次：上级会话现在是完全访问、或记在 user-yolo.txt 里 → 放行；
#   ④ 破坏性命令要问 Eric（Eric 2026-11-30：「破坏型命令，就是破坏型的指令，还有行为都是要问我一下的，其他的无所谓。」）：
#      handoff_card.py 回「ask」，命中写 perm.log 留痕（第 17 棒曾放开，第 19 棒按这句原话改回）。
# v2.2 权限继承（2026-11-30，第 18 棒）：点过完全访问的事实按整个系列传下去，库里有事件行的会话同步进 user-yolo.txt；细目在 handoff_card.py 的 do_allow／inherit。
# v2.2 破坏性命令守卫（2026-11-30，第 19 棒）：钩子输入里出现破坏性字样（下面的粗筛，宁多勿漏）就调 python 精判；
#   不在放行范围里的会话（Eric 自己开的完全访问对话）也走这条路——精判是破坏性命令就回「ask」，其余照旧不出决策。
# 规则细目在 handoff_card.py 的 do_allow。快路径：不在名单里、不是登记在册的棒、不是子代理、没有待接力的棒、也没碰破坏性字样 → 零输出退出。
# v2.3（2026-12-12）：加本地模型物理上限守卫——本地供应商的会话输入到上限表（~/.zcode/hooks/local_model_ceilings.txt）的线后，
#   拦与交接无关的工具调用（deny）、放行交接要用的；哨兵 session_limit_check.sh 同步到线强制提醒。细目见下面 v2.3 注块。
# 安全约定：任何异常一律静默 exit 0（不出决策＝照常走原有审批），绝不阻塞对话。
IFS= read -r -d '' -t 2 STDIN_JSON || true
# 子代理的工具调用可能只在 stdin JSON 里有 session_id（env 没带）——先从 stdin 补。
# 2026-12-11 第 10 棒修：此前 SID 为空时在第一行就 exit 0，fire.log 里子代理 0 条记录＝钩子从没为子代理出过决策，
# 子代理每个工具调用都掉回平台审批弹窗（Eric 12-11 晚为此发火）。
if [ -z "${CLAUDE_SESSION_ID:-}" ]; then
  SID=$(printf '%s' "$STDIN_JSON" | LC_ALL=C grep -o '"session_id"[[:space:]]*:[[:space:]]*"[A-Za-z0-9_-]*"' | head -1 | sed 's/.*"\([A-Za-z0-9_-]*\)"$/\1/')
else
  SID="$CLAUDE_SESSION_ID"
fi
ORIG="$SID"   # v2.2 权限继承（第 18 棒）：原来的调用方；子代理换成上级会话去问以后，perm.log 靠它记下子代理自己的 ID
H="$HOME/.zcode/handoff"
REG="${HANDOFF_REGISTRY:-$H/series.json}"
ALLOW="${HANDOFF_ALLOW:-$H/allow-sessions.txt}"
GRANT="${HANDOFF_GRANT:-$H/user-yolo.txt}"
DB="$HOME/.zcode/cli/db/db.sqlite"
STATE="$HOME/.zcode/hooks/.state"
[ -n "$SID" ] || exit 0
case "$SID" in *[!A-Za-z0-9_-]*) exit 0 ;; esac
printf '%s\n' "$(date '+%F %T') tag=handoff-perm sid=$SID py=${HANDOFF_PY:-$(command -v python3 2>/dev/null || echo /usr/bin/python3)}" >> "$STATE/fire.log" 2>/dev/null
# v2.3 本地模型物理上限守卫（2026-12-12；Eric 令：「不论让模型在干什么，只要该接力的，它就能知道并且接力」——
#   上一棒 324K 卡死复盘：只靠提醒拦不住工具循环，到线后模型必须只剩交接这条路可走）。
#   上限表＝~/.zcode/hooks/local_model_ceilings.txt（模型名 线；* 默认线），只对供应商 local* 的会话生效；
#   到线后：与交接无关的工具调用 deny（读、写、编辑、handoff_card.py、建会话／改名等交接要用的放行），
#   留痕 ceiling_guard.log；查不到模型／不是本地供应商 → 零介入。任何异常静默退出，绝不阻塞对话。
CG_OUT=$(sqlite3 "file:$DB?mode=ro" ".timeout 2000" "SELECT 'P|' || COALESCE(parent_id,'') FROM session WHERE id='$SID'; SELECT 'U|' || COALESCE((SELECT provider_id FROM model_usage WHERE session_id='$SID' AND input_tokens>0 ORDER BY started_at DESC LIMIT 1),'') || '|' || COALESCE((SELECT model_id FROM model_usage WHERE session_id='$SID' AND input_tokens>0 ORDER BY started_at DESC LIMIT 1),'') || '|' || COALESCE((SELECT input_tokens FROM model_usage WHERE session_id='$SID' AND input_tokens>0 ORDER BY started_at DESC LIMIT 1),0);" 2>/dev/null) || CG_OUT=""
CG_P=$(printf '%s\n' "$CG_OUT" | sed -n 's/^P|//p' | head -n 1)
CG_ROW=$(printf '%s\n' "$CG_OUT" | sed -n 's/^U|//p' | head -n 1)
case "$CG_P" in
  sess_*)   # 审核 P2-04：子代理按上级会话的用量守卫——上级到线，子代理就是它在跑的工具循环
    CG_ROW=$(sqlite3 "file:$DB?mode=ro" ".timeout 2000" "SELECT COALESCE((SELECT provider_id FROM model_usage WHERE session_id='$CG_P' AND input_tokens>0 ORDER BY started_at DESC LIMIT 1),'') || '|' || COALESCE((SELECT model_id FROM model_usage WHERE session_id='$CG_P' AND input_tokens>0 ORDER BY started_at DESC LIMIT 1),'') || '|' || COALESCE((SELECT input_tokens FROM model_usage WHERE session_id='$CG_P' AND input_tokens>0 ORDER BY started_at DESC LIMIT 1),0);" 2>/dev/null) || CG_ROW="" ;;
esac
if [ -n "$CG_ROW" ]; then
  CG_PROV="${CG_ROW%%|*}"; CG_REST="${CG_ROW#*|}"; CG_MODEL="${CG_REST%%|*}"; CG_IN="${CG_REST#*|}"
  case "$CG_IN" in ''|*[!0-9]*) CG_IN=0 ;; esac
  CG_CEIL=""
  case "$CG_PROV" in
    local*)
      CG_CEIL=$(awk -v m="$CG_MODEL" '$1==m && $2 ~ /^[0-9]+$/ {print $2; exit}' "$HOME/.zcode/hooks/local_model_ceilings.txt" 2>/dev/null)
      [ -n "$CG_CEIL" ] || CG_CEIL=$(awk -v m='*' '$1==m && $2 ~ /^[0-9]+$/ {print $2; exit}' "$HOME/.zcode/hooks/local_model_ceilings.txt" 2>/dev/null)
      case "$CG_CEIL" in ''|*[!0-9]*) CG_CEIL="" ;; esac ;;
  esac
  if [ -n "$CG_CEIL" ] && [ "$CG_IN" -ge "$CG_CEIL" ]; then
    CG_TOOL=$(printf '%s' "$STDIN_JSON" | LC_ALL=C grep -o '"tool_name"[[:space:]]*:[[:space:]]*"[A-Za-z_0-9:]*"' | head -n 1 | sed 's/.*"\([A-Za-z_0-9:]*\)"$/\1/')
    printf '%s %s %s in=%s tool=%s\n' "$(date '+%F %T')" "$SID" "$CG_MODEL" "$CG_IN" "${CG_TOOL:-?}" >> "$STATE/ceiling_guard.log" 2>/dev/null
    CG_NL=$(wc -l < "$STATE/ceiling_guard.log" 2>/dev/null | tr -d '[:space:]')   # 审核 P2-02：留痕超 200 行截到末 50（仿 cost_err.log）
    case "$CG_NL" in ''|*[!0-9]*) CG_NL=0 ;; esac
    [ "$CG_NL" -gt 200 ] && tail -n 50 "$STATE/ceiling_guard.log" > "$STATE/ceiling_guard.log.tmp" 2>/dev/null && mv "$STATE/ceiling_guard.log.tmp" "$STATE/ceiling_guard.log" 2>/dev/null
    CG_ALLOW=0
    if [ -n "$CG_TOOL" ]; then   # 审核 P2-01：stdin 没读到／解析不出工具名就不出决策（落回原有审批），不误拦
      case "$CG_TOOL" in
        Read|Write|Edit|Glob|Grep|TodoWrite|CreateSession|RenameSession|OpenSession|ListSessions|ReadSession|WaitSessions|TaskStop|AskUserQuestion|ForkSession|InterruptSession) CG_ALLOW=1 ;;
        Bash) printf '%s' "$STDIN_JSON" | LC_ALL=C grep -q 'handoff_card\.py' && CG_ALLOW=1 ;;
      esac
      if [ "$CG_ALLOW" -eq 0 ]; then
        printf '{"hookSpecificOutput":{"hookEventName":"PreToolUse","permissionDecision":"deny","permissionDecisionReason":"【会话到线·本地模型物理上限】本会话输入已到该模型的实测安全上限，这个工具调用被拦截，防止会话卡死。现在只做交接：①把任务状态写实到状态文件（Read／Write／Edit 不受限）；②运行 python3 ~/.zcode/hooks/handoff_card.py relay --session 本会话ID --workspace 工作区路径 --state 状态文件（Bash 里含 handoff_card.py 的命令不受限）；③严格照脚本打印的接力指令做（CreateSession→改名→adopt 都不受限），完成后结束回合。这是上下文安全措施，不是任务收尾。"}}\n'
        exit 0
      fi
    fi
  fi
fi
[ -s "$REG" ] || exit 0
# v2.2 破坏性命令守卫：先把钩子输入读进来（之后由这里转给 python）；粗筛命中才多花一趟 python，精判和清单都在 handoff_card.py。
# stdin 已在开头读好（子代理修复）：INPUT=STDIN_JSON。
INPUT="$STDIN_JSON"
# 粗筛对的是 JSON 原文：命令里的制表符、换行在 JSON 里是 \t、\n 两个字符，所以空白处写成「非字母数字或转义序列」。
HINT='rm([^A-Za-z0-9_]|\\[tnrf]|\\u[0-9a-fA-F]{4}){1,12}-|sudo|git.{0,8}(push|clean|checkout|restore|branch|stash|reset)|--hard|-(-)?delete|mkfs|dd.{0,8}if=|diskutil|(^|[^A-Za-z])(shutdown|reboot|halt|poweroff)([^A-Za-z]|$)|:\(\)|truncate([^A-Za-z]|$)|shred|sfdisk|fdisk|-exec.{0,8}rm|/dev/(disk|rdisk|sd|hd|nvme)|crontab'
DANGERHIT=0
printf '%s' "$INPUT" | LC_ALL=C grep -Eq "$HINT" 2>/dev/null && DANGERHIT=1
PENDING=0
grep -q '"status": "pending"' "$REG" 2>/dev/null && PENDING=1
SUB=0
LISTED=0
grep -qx "$SID" "$ALLOW" 2>/dev/null && LISTED=1
grep -qx "$SID" "$GRANT" 2>/dev/null && LISTED=1
if [ "$LISTED" -eq 0 ]; then
  case "$SID" in *subagent*)
    # 子代理认它的父会话（新棒派出的子代理同样继承）；查不到父会话就不介入
    P=$(sqlite3 "file:$DB?mode=ro" "SELECT COALESCE(parent_id,'') FROM session WHERE id='$SID'" 2>/dev/null) || P=""
    case "$P" in
      sess_*) SID="$P"; SUB=1
               grep -qx "$SID" "$ALLOW" 2>/dev/null && LISTED=1
               grep -qx "$SID" "$GRANT" 2>/dev/null && LISTED=1 ;;
    esac ;;
  esac
fi
if [ "$LISTED" -eq 0 ] && [ "$SUB" -eq 0 ]; then
  # v2.2：是登记在册的棒 → 也调 python（它可能刚被 Eric 切成完全访问，当场升级系列）
  if ! grep -qF "\"$SID\"" "$REG" 2>/dev/null; then
    # v2.2 破坏性命令守卫：粗筛命中 → 调 python 精判（不在放行范围的会话也一样）；其余照旧走快路径
    [ "$PENDING" -eq 1 ] || [ "$DANGERHIT" -eq 1 ] || exit 0
    if [ "$DANGERHIT" -eq 0 ]; then
      # 待接力期间，只有「比这根棒晚出生」的会话才可能是承接它的；更早出生的老会话直接走快路径，
      # 不让一次待接力给全机每次工具调用都加一趟 python。
      SINCE=$(grep -o '"pending_since_ts": [0-9]*' "$REG" 2>/dev/null | grep -o '[0-9]*$' | head -1)
      BORN=$(sqlite3 "file:$DB?mode=ro" "SELECT COALESCE(MAX(time_created),0) FROM session WHERE id='$SID'" 2>/dev/null)
      [ -n "$SINCE" ] && [ -n "$BORN" ] && [ "$BORN" -ge "$SINCE" ] || exit 0
    fi
  fi
fi
printf '%s' "$INPUT" | HANDOFF_ACTOR="$ORIG" "${HANDOFF_PY:-$(command -v python3 2>/dev/null || echo /usr/bin/python3)}" "$HOME/.zcode/hooks/handoff_card.py" allow --session "$SID" 2>>"$H/hook-errors.log"
exit 0
