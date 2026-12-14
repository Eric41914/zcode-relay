#!/bin/sh
# 会话用量阈值哨兵（PostToolUse+UserPromptSubmit双事件钩子；2026-11-16 v2 → 2026-11-23 v4 接力监管 → 2026-11-24 v5 双档 → 2026-11-26 v6 接力自动化 → 2026-11-27 v6.1 待接力的棒代建 → 2026-12-02 v6.2 到线提醒自带比账结果 → 2026-12-05 v6.3 按比账判定触发 → 2026-12-05 v6.4 保护期内也留痕、再次提醒按节省率 → 2026-12-11 v6.5 软接力三方判定）
# v6.5（2026-12-11，同对话软接力；Eric 2026-12-10 提案＋2026-12-11「可以，就这么做」）：比账改三方 min(继续, 软接力, 硬接力)——
#   handoff_card.py v2.6 的 cost 新增判定 soft（同对话压缩接力比开新对话省）；soft 和 relay 共用 $SID.limit 标记的防骚扰逻辑
#   （同一请求数只提醒一次、再次提醒按节省率＋10 个百分点），soft 的节省率取机器行 SS50 字段；
#   soft 提醒文字给压缩 pass 的做法（状态文件增量→遗忘预算自答→soft 校验提交→同对话继续），不叫模型去 relay。
#   forced／hard 不变：安全线照旧开新对话，软接力只管经济档。配 handoff_card.py v2.6。
# v6.6（2026-12-12，本地模型物理上限；Eric 2026-12-12：「不论让模型在干什么，只要该接力的，它就能知道并且接力」）：
#   本地模型的窗口远小于云端 60 万线（Qwen4 窗口 512K，实测 325K 输入在并发下一条请求卡 202 秒无首 token——桌面替换会话
#   sess_222a7c10 卡死复盘）。上限表 ~/.zcode/hooks/local_model_ceilings.txt（模型名 线，* 是本地供应商默认线），
#   供应商不是 local* 的会话不适用。到线（LAST_IN≥上限）就强制提醒，不受防骚扰标记抑制、保护期内也提，且这笔
#   请求不再调比账（安全优先于经济留痕）；到线的 4/5（如 240K）先按请求数提醒一次（$SID.ceil 标记）。
#   配套：relay|soft 判定提过一次后，比账判定没变也每 30 个请求重提一次（防静音——上一棒只在第 109 请求提过一次，
#   模型没接力就再也听不到，跑到 324K 卡死）。handoff_perm.sh 同步加物理上限守卫（到线拦截与交接无关的工具调用）。
#   v6.6②③（Eric 2026-12-12 追加：「比较也放进本地模型里……并且不能受那个防骚扰的那个提醒」）：
#   ② 到线（≥上限）也照跑比账，判定结果一并带进物理上限提醒（比账跑不出来就不带）；
#   ③ 本地模型会话（provider local*）的 relay／soft／observe 判定不走防骚扰抑制——判定命中就每次都提
#      （标记照写，会话中途换成云端模型时防骚扰逻辑仍可用；30 请求重提的兜底对云端会话保留）。
# v6（Eric 2026-11-26 令：接力时完全自动化改系列名、保连贯，所有对话检测到接力就自动接力、自动接续）：
#   到线不再弹窗问用户，改为先比账（handoff_card.py cost，即 AGENTS.md 审核用量细则 5a）再自动定继续或接力；
#   接力一律走 handoff_card.py relay（系列名、棒次、首消息、建会话参数全由脚本给，AI 只写状态文件）；
#   原分支二（按本工作区 HANDOFF.md 检测接力）删除，改由 handoff_hook.sh 按系列登记簿检测。
# v6.4（2026-12-05，规则体检·第 10 棒；Eric 2026-12-05 原话：「保护期内记录比账」「再次提醒改成「隔 10 个请求」……这些都做了，按原样做会适得其反，
#   所以改了参数的按照你改的来做」；方案＝rules-review/sc-answer-limit-20261205.md，第二项照它原来说的「节省率再提高至少 10 个百分点才再次提示」）：
#   ① 启动保护期（请求数不到 14）也比账，结果照旧往 cost_inject.log 留痕并标 PHASE=startup；经济提醒照旧不发，60 万安全上限（forced）在保护期内照常提醒
#      （取代 v6.3「前 13 个请求不比账」；请求数 0 时没有数可比，不调比账）；
#   ② relay 提醒过一次之后，只有中位情形的节省率（cost 首行 S50）比上次提醒时再高 10 个百分点以上才再提；上次是 hard 提醒的（标记只有请求数）照旧隔 10 个请求；
#      方案里另一半「阶段从不安全变成安全才再提」靠安全边界判定，没做；
#   ③ cost_inject.log 留痕行在原来 4 段后面加 V＝判定、PHASE＝startup／run、机器首行里的 OLD25／OLD40／OLD10／OLD15（取消掉的旧线，只记录）。
#   hard／forced 的判定和提醒方式不变；配 handoff_card.py v2.5.4（首行才有那四个字段、保护期内也能比账）。
#   ④ 比账没跑出来（python 起不来、脚本出错、首行认不出）时，60 万安全上限不等比账，按用量库的数照常提醒（不带比账说明）；
#      线从 handoff_card.py 的 HARD_INPUT 读，读不到按 60 万（规则体检·第 11 棒自查加的保险：v6.3 起比账一坏，连安全上限一起哑）。
#   ⑤ 第 12 棒独立终审后修四处（patch_sentinel_v64b.py）：最近单次输入取最后一个有输入记录的请求（被取消、出错的请求存 0，
#      原来尾行是取消行时提醒正文会写「最近单次输入 0K token」）；接力提醒提过之后不再打观察区提醒（15 万档换档时判定会从接力退回观察，
#      两条提醒背靠背互相矛盾）；relay 标记第 2 段认不出时退回隔 10 个请求（不然永远哑）；nodata 不写缓存（缓存只按请求数区分）。
# v6.3（2026-12-05，规则体检·第 9 棒；Eric 2026-12-05 原话：「很多时候……它可能它刚调用一点，然后刚任务 理解完毕之后就到软线了」）：
#   为什么改：实测单次输入首次到 10 万发生在中位第 10 个请求——正是新会话刚读懂材料的时候，旧软线（25 个请求或 10 万）在这时提醒
#   「收尾、不再开新的大步骤」，任务刚理解完就劝收尾，两头不讨好。方案＝rules-review/sc-answer-limit-20261205.md（草稿层）。
#   改了什么：取消请求数线（软 25／硬 40／旧 80）、固定 token 线（软 10 万／硬 15 万／旧 30 万）、REARM 和 v5_install_ts 新旧会话分支
#   （所有会话同一套规则），改按 handoff_card.py cost 的机器判定触发（输出首行 VERDICT=…，第二行起是给人看的说明）。
#   触发条件一览（前 13 个有值请求＝启动保护期：v6.3 时什么都不做，v6.4 起也比账、留痕，60 万安全上限照常提醒；
#   第 1 个请求起每个请求数先查比账缓存 $SID.costcache，同请求数不重调 python；nodata 不写缓存）：
#     forced　单次输入已到 60 万安全上限 → 每次请求数变了都提醒（不走防骚扰标记），不论比账一律换会话；
#     hard　　接近安全上限 → 同一请求数只提醒一次（$SID.limit 记上次提醒的请求数），不另设 REARM；
#     relay　 比账判接力更省 → 同一判定不重复提醒（$SID.limit：第 1 段请求数、第 2 段上次提醒时的中位节省率；有信的那轮顺延、标记不前进）；
#     observe 观察区 → 每会话只提醒一次（$SID.softlimit），只作经济性提示、不是收尾指令；
#     continue／startup／nodata／认不出的判定 → 什么都不打印；比账跑不出来或首行认不出 → 最近单次输入到 60 万的照常提醒安全上限（不带比账说明），其余什么都不打印（跑不出来记 cost_err.log，超 200 行截到末 50 行）。
#   提醒文字一律不出现「收尾：」「不再开新的大步骤」；比账说明原文经 JSON 转义嵌进 additionalContext（同 v6.2 cost_json 的做法）。

# v5 的双档阈值、REARM、v5_install_ts 新旧会话分支已于 v6.3 全部取消（历史阈值见 NOTES-20261202-sentinel-v62.md）；
#   取旧会话裁决仍先 WaitSessions 等旧会话跑完，再 handoff_card.py lastmsg（不用 ReadSession 翻页）。

# 钩子=本地shell+sqlite只读查询＋每个请求数至多一次 python 比账（v6.4 起第 1 个请求起），未触发时零输出零AI token
# 安全约定：任何异常一律静默 exit 0，绝不阻塞对话。
DB="$HOME/.zcode/cli/db/db.sqlite"
STATE_DIR="$HOME/.zcode/hooks/.state"
SID="${CLAUDE_SESSION_ID:-}"
MIN_CNT=14   # 启动保护期：前 13 个请求也比账、留痕（标 PHASE=startup），只有 60 万安全上限提醒（v6.4）。这个数只决定留痕行的 PHASE；
              # 「满 14 个请求起才做经济提醒」的门槛在 handoff_card.py 的 cost_eval 里，按有值的请求数算（有取消行时两者不相等）


# 无条件心跳（诊断用，零token）：证明钩子执行过及其拿到的环境
mkdir -p "$STATE_DIR" 2>/dev/null
printf '%s\n' "$(date '+%F %T') tag=${1:-none} sid=$SID" >> "$STATE_DIR/fire.log" 2>/dev/null
tail -50 "$STATE_DIR/fire.log" > "$STATE_DIR/fire.log.tmp" 2>/dev/null && mv "$STATE_DIR/fire.log.tmp" "$STATE_DIR/fire.log" 2>/dev/null
date +%s > "$STATE_DIR/limit_alive" 2>/dev/null   # 心跳（修 2026-11-26 笔误 *[!0-6]* 曾让哨兵全哑 25 分钟而无人知）

[ -n "$SID" ] || exit 0
case "$SID" in *[!A-Za-z0-9_-]*) exit 0 ;; esac
[ -f "$DB" ] || exit 0

# —— 接力信箱（2026-11-27）：有发给本会话的未读信就先取出来；最后统一决定打印什么（有信只打印信），
# 所以下面任何一条提前退出都不可能把取走的信弄丢。
# 放在所有提前退出之前（过线的忙会话会在下面的到线分支里提前退出，恰恰是最需要收信的那种）。
# 信箱检查放在这个老钩子里而不单独注册：实测配置改动前就开着的会话不会带上新注册的钩子，这个哨兵却对所有会话都在位。
# 有信才调 python；不读 stdin；报错留档到 hook-errors.log。
# v6.1（2026-11-27）：登记簿里有待接力的棒（没人在占位建）也调 hook，由 hook 请本会话代建（Eric：接力不许要用户操作）。
# 放这里是因为这个哨兵对所有会话都在位（配置改动前开着的旧会话不带后来注册的钩子）。
H="$HOME/.zcode/handoff"
MAIL=""
if [ -s "$H/series.json" ] && { [ -e "$H/unread/$SID" ] || grep -q '"status": "pending"' "$H/series.json" 2>/dev/null; }; then
  MAIL=$("${HANDOFF_PY:-$(command -v python3 2>/dev/null || echo /usr/bin/python3)}" "$HOME/.zcode/hooks/handoff_card.py" hook --session "$SID" --marker "$STATE_DIR/$SID.legdone" --no-stdin 2>>"$H/hook-errors.log")
fi

# v6.3（2026-12-05）：比账按请求数缓存、按机器判定（cost 输出首行 VERDICT=…）分档触发。钩子在每个会话每次请求前后都会跑，必须便宜：
# 平时一次 sqlite 查询；第 1 个请求起，cost 本体每个「请求数」至多调一次（nodata 除外，不缓存；同请求数直接用缓存 $SID.costcache：第 1 行请求数、
# 第 2 行起 cost 原样输出；写缓存用同目录临时文件＋mv 原子替换），说明文字的 JSON 转义沿用 v6.2 的轻量 python 管道、只在真要打印提醒时才跑；
# 拿到新比账结果时照 v6.2 往 cost_inject.log 追加一行 时间 SID CNT LAST_IN。
# v6.4：保护期内（请求数不到 14）也比账；留痕行在原来 4 段后面带 V＝判定、PHASE＝startup／run 和机器首行里的四个旧线字段。
# 比账跑不出来（退出码非零或输出为空）＝没有比账：不做经济提醒，往 cost_err.log 追加一行（日期 SID），超过 200 行先截到末 50 行。
cost_fail() {
  ERRLOG="$STATE_DIR/cost_err.log"
  printf '%s %s\n' "$(date '+%F %T')" "$SID" >> "$ERRLOG" 2>/dev/null
  NL=$(wc -l < "$ERRLOG" 2>/dev/null | tr -d '[:space:]')   # wc 的输出可能带空白，先去掉再当数字用
  case "$NL" in ''|*[!0-9]*) return 0 ;; esac
  [ "$NL" -gt 200 ] && tail -50 "$ERRLOG" > "$ERRLOG.tmp" 2>/dev/null && mv "$ERRLOG.tmp" "$ERRLOG" 2>/dev/null
  return 0
}

cost_out() {
  CACHE="$STATE_DIR/$SID.costcache"
  if [ -f "$CACHE" ]; then
    CC_CNT=$(sed -n '1p' "$CACHE" 2>/dev/null)
    case "$CC_CNT" in ''|*[!0-9]*) CC_CNT="" ;; esac
    if [ -n "$CC_CNT" ] && [ "$CC_CNT" -eq "$CNT" ]; then
      sed '1d' "$CACHE" 2>/dev/null
      return 0
    fi
  fi
  OUT=$("${HANDOFF_PY:-$(command -v python3 2>/dev/null || echo /usr/bin/python3)}" "$HOME/.zcode/hooks/handoff_card.py" cost --session "$SID" 2>/dev/null) || { cost_fail; return 0; }
  [ -n "$OUT" ] || { cost_fail; return 0; }
  L1=$(printf '%s\n' "$OUT" | sed -n '1p')
  case "$L1" in VERDICT=*) CV="${L1#VERDICT=}"; CV="${CV%% *}" ;; *) CV="?" ;; esac   # v6.4：留痕行带判定
  if [ "$CV" != "nodata" ]; then   # nodata 不写缓存（第 12 棒终审）：缓存只按请求数区分，同一请求数下最后一行若补上输入记录，缓存的 nodata 会吞掉安全提醒
    TMPF="$CACHE.tmp.$$"
    { printf '%s\n' "$CNT"; printf '%s\n' "$OUT"; } > "$TMPF" 2>/dev/null && mv "$TMPF" "$CACHE" 2>/dev/null
  fi
  FLAGS=$(printf '%s\n' "$L1" | sed -n 's/.*\(OLD25=[01] OLD40=[01] OLD10=[01] OLD15=[01]\).*/\1/p')   # 和机器首行里的四个旧线字段（只记录）
  if [ "$CNT" -ge "$MIN_CNT" ]; then PHASE=run; else PHASE=startup; fi                           # startup＝启动保护期内的留痕
  printf '%s %s %s %s V=%s PHASE=%s%s\n' "$(date '+%F %T')" "$SID" "$CNT" "$LAST_IN" "$CV" "$PHASE" "${FLAGS:+ $FLAGS}" >> "$STATE_DIR/cost_inject.log" 2>/dev/null
  printf '%s\n' "$OUT"
  return 0
}

esc_body() {
  printf '%s' "$BODY" | "${HANDOFF_PY:-$(command -v python3 2>/dev/null || echo /usr/bin/python3)}" -c 'import sys, json; print(json.dumps(sys.stdin.read().strip(), ensure_ascii=False)[1:-1])' 2>/dev/null
}


tenths() {   # "+17.9"／"-2.0" → 整数 179／-20（v6.4；认不出回空）
  case "$1" in ''|*[!+0-9.-]*) return 1 ;; esac   # 「-」必须放在最后：写成 +-0 会被当成一个字符区间（+ 到 0），1～8 全被排除、合法输入全拒（第 11 棒测试抓到）
  t=${1#+}
  case "$t" in -*) sign=-1; t=${t#-} ;; *) sign=1 ;; esac
  a=${t%.*}; b=${t#*.}
  [ "$b" = "$t" ] && b=0
  case "$a$b" in ''|*[!0-9]*) return 1 ;; esac
  echo $((sign * (a * 10 + b)))
}


limits_body() {
# 一次 sqlite 查询拿请求数、最近单次输入和该会话最近用的模型／供应商（v6.3：不再看首个请求时间，v5_install_ts 新旧会话分支取消；
#   第 12 棒终审：最近单次输入取最后一个有输入记录的请求——被取消、出错的请求存 0，和比账首行的 X 是同一个数；
#   v6.6：末尾两列模型／供应商给物理上限用，都取「最后一个有输入的请求」，查不到为空）
ROW=$(sqlite3 "$DB" ".timeout 2000" "SELECT COUNT(*) || '|' || COALESCE((SELECT input_tokens FROM model_usage WHERE session_id='$SID' AND input_tokens > 0 ORDER BY started_at DESC LIMIT 1),0) || '|' || COALESCE((SELECT model_id FROM model_usage WHERE session_id='$SID' AND input_tokens > 0 ORDER BY started_at DESC LIMIT 1),'') || '|' || COALESCE((SELECT provider_id FROM model_usage WHERE session_id='$SID' AND input_tokens > 0 ORDER BY started_at DESC LIMIT 1),'') FROM model_usage WHERE session_id='$SID';" 2>/dev/null) || return 0
[ -n "$ROW" ] || return 0
CNT="${ROW%%|*}"; REST="${ROW#*|}"; LAST_IN="${REST%%|*}"; REST="${REST#*|}"; CMODEL="${REST%%|*}"; PROV="${REST#*|}"
case "$CNT" in ''|*[!0-9]*) return 0 ;; esac
case "$LAST_IN" in ''|*[!0-9]*) LAST_IN=0 ;; esac

# 启动保护期（v6.3 起有，v6.4 改）：这正是新会话刚读懂材料的阶段，经济提醒两头不讨好（Eric 2026-12-05）——
#   保护期内照样比账并留痕（标 PHASE=startup），经济提醒一律不发；60 万安全上限（forced）在保护期内照常提醒。
#   一个请求都还没有（请求数 0）时没有数可比，直接走。
[ "$CNT" -ge 1 ] || return 0

# v6.6 本地模型物理上限（安全档，优先于一切经济档，也不看启动保护期）：
#   上限表在 ~/.zcode/hooks/local_model_ceilings.txt（模型名 线；* 是本地供应商其他模型的默认线），
#   供应商不是 local* 的会话不适用。到线（LAST_IN≥上限）每次都提醒（无标记、无防骚扰）；到线的 4/5 按请求数提醒一次（$SID.ceil）。
if [ "$LAST_IN" -ge 1 ]; then
  CEIL=""
  case "$PROV" in
    local*)
      CEIL=$(awk -v m="$CMODEL" '$1==m && $2 ~ /^[0-9]+$/ {print $2; exit}' "$HOME/.zcode/hooks/local_model_ceilings.txt" 2>/dev/null)
      [ -n "$CEIL" ] || CEIL=$(awk -v m='*' '$1==m && $2 ~ /^[0-9]+$/ {print $2; exit}' "$HOME/.zcode/hooks/local_model_ceilings.txt" 2>/dev/null)
      case "$CEIL" in ''|*[!0-9]*) CEIL="" ;; esac ;;
  esac
  if [ -n "$CEIL" ] && [ "$LAST_IN" -ge "$CEIL" ]; then
    LAST_K=$((LAST_IN / 1000)); CEIL_K=$((CEIL / 1000))
    # v6.6②（Eric 2026-12-12 追加：「比较也放进本地模型里」）：到线也照跑比账，结果一并带进提醒（比账跑不出来就不带）
    COUT=$(cost_out)
    CL1=$(printf '%s\n' "$COUT" | sed -n '1p')
    BODY=""
    case "$CL1" in VERDICT=*) BODY=$(printf '%s\n' "$COUT" | sed '1d') ;; esac
    printf '{"additionalContext":"【会话到线·本地模型物理上限】本会话最近单次输入 %sK，已到该模型的实测安全上限 %sK。这种尺寸的请求 prefill 可能一条就要几分钟，随时可能卡死，继续调用工具只会更糟。立即停止手头的工具循环，下一个动作就是交接：①把任务状态写实到状态文件（Read／Write／Edit 不受限）；②运行 python3 ~/.zcode/hooks/handoff_card.py relay --session 本会话ID --workspace 工作区路径 --state 状态文件；③严格照脚本打印的接力指令做（CreateSession→改名→adopt），完成后结束回合。这是上下文安全措施，不是任务收尾，任务范围和质量不变。%s"}' "$LAST_K" "$CEIL_K" "$(esc_body)"
    return 0
  fi
  if [ -n "$CEIL" ]; then
    APPROACH=$((CEIL * 4 / 5))
    if [ "$LAST_IN" -ge "$APPROACH" ]; then
      CMARK="$STATE_DIR/$SID.ceil"
      SHOW=1
      if [ -f "$CMARK" ]; then
        set -- $(cat "$CMARK" 2>/dev/null); CL=${1:-0}
        case "$CL" in ''|*[!0-9]*) CL=0 ;; esac
        [ "$CNT" -eq "$CL" ] && SHOW=0
      fi
      if [ "$SHOW" -eq 1 ]; then
        LAST_K=$((LAST_IN / 1000)); CEIL_K=$((CEIL / 1000))
        [ -n "$MAIL" ] || printf '%s' "$CNT" > "$CMARK" 2>/dev/null   # 审核P1-01：有信的那轮提醒顺延，标记不前进（同 hard／relay 分支的规矩）
        printf '{"additionalContext":"【会话到线·接近本地模型物理上限】本会话最近单次输入 %sK，接近该模型的实测安全上限 %sK。做完手头这一步并验证完立刻交接（写状态文件→python3 ~/.zcode/hooks/handoff_card.py relay →照脚本打印的接力指令做），不要开新的工具循环；这是上下文安全措施，不是任务收尾。"}' "$LAST_K" "$CEIL_K"
        return 0
      fi
    fi
  fi
fi

OUT=$(cost_out)
L1=$(printf '%s\n' "$OUT" | sed -n '1p')
case "$L1" in
  VERDICT=*) V="${L1#VERDICT=}"; V="${V%% *}";;
  *) V="?" ;;                # 没有比账：跑不出来，或首行没有机器判定
esac
if [ "$V" = "?" ]; then    # v6.4 保险：比账没跑出来时 60 万安全上限不等比账，按用量库的数照常提醒（不带比账说明）；其余照旧什么都不打印
  HARD_IN=$(sed -n 's/^HARD_INPUT *= *\([0-9][0-9]*\).*/\1/p' "$HOME/.zcode/hooks/handoff_card.py" 2>/dev/null | head -n 1)
  case "$HARD_IN" in ''|*[!0-9]*) HARD_IN=600000 ;; esac   # 读不到 handoff_card.py 的 HARD_INPUT 就按 60 万
  if [ "$LAST_IN" -ge "$HARD_IN" ]; then
    LAST_K=$((LAST_IN / 1000))
    printf '{"additionalContext":"【会话到线·安全上限】本会话最近单次输入 %sK token，已到 60 万安全上限，不论比账一律换会话（这次比账没跑出来，这条按用量库的数直接提醒）。按到线流程交接（状态文件→relay→照脚本打印的接力指令做）；这是上下文安全措施，不是任务收尾，任务范围和质量要求不变。用户当次明确说过在本会话做完的也照换，并在交接卡片第 3 节写明他的原话。"}' "$LAST_K"
  fi
  return 0
fi
S50=$(printf '%s\n' "$L1" | sed -n 's/.* S50=\([+-]\{0,1\}[0-9.]*\)% .*/\1/p')   # v6.4：relay 再次提醒要和上次提醒时的中位节省率比
SS50=$(printf '%s\n' "$L1" | sed -n 's/.* SS50=\([+-]\{0,1\}[0-9.]*\)% .*/\1/p')   # v6.5：soft 判定的再次提醒按软接力的中位节省率比（机器行里 SS50 在 S50 之后，两个正则各认各的）
BODY=$(printf '%s\n' "$OUT" | sed '1d')
LAST_K=$((LAST_IN / 1000))

case "$V" in
forced)
  # 单次输入已到 60 万安全上限：每次请求数变了都提醒（不走防骚扰标记）
  printf '{"additionalContext":"【会话到线·安全上限】本会话最近单次输入 %sK token，已到 60 万安全上限，不论比账一律换会话。按到线流程交接（状态文件→relay→照脚本打印的接力指令做）；这是上下文安全措施，不是任务收尾，任务范围和质量要求不变。用户当次明确说过在本会话做完的也照换，并在交接卡片第 3 节写明他的原话。%s"}' "$LAST_K" "$(esc_body)"
  return 0 ;;
hard)
  MARKER="$STATE_DIR/$SID.limit"
  if [ -f "$MARKER" ]; then
    set -- $(cat "$MARKER" 2>/dev/null); LASTA=${1:-}
    case "$LASTA" in ''|*[!0-9]*) LASTA=0 ;; esac
    [ "$CNT" -eq "$LASTA" ] && return 0   # 同一请求数只提醒一次（不另设 REARM）
  fi
  [ -n "$MAIL" ] || printf '%s' "$CNT" > "$MARKER" 2>/dev/null   # 有信的那轮提醒顺延，标记不前进
  printf '{"additionalContext":"【会话到线·接近安全上限】本会话最近单次输入 %sK token，再加 3 个请求就到 60 万安全上限。做完手头这一步并验证完，下一个自然边界必须换会话（到线流程同上）；这是安全措施，不是任务收尾，不缩减范围、不降质量。%s"}' "$LAST_K" "$(esc_body)"
  return 0 ;;
relay|soft)
  MET=S; SAV="$S50"
  if [ "$V" = soft ] && [ -n "$SS50" ]; then MET=SS; SAV="$SS50"; fi   # v6.5：soft 按 SS50 防骚扰；标记第 3 段带口径（R-03：S↔SS 混口径没法比 +10pp，退回隔 10 个请求）
  LOCAL=0; case "$PROV" in local*) LOCAL=1 ;; esac   # v6.6③（Eric 2026-12-12：「不能受那个防骚扰的那个提醒」）：本地模型会话不走防骚扰抑制，判定是 relay/soft 就每次都提（标记照写，中途换云端模型仍可用）
  MARKER="$STATE_DIR/$SID.limit"
  if [ "$LOCAL" -eq 0 ] && [ -f "$MARKER" ]; then
    set -- $(cat "$MARKER" 2>/dev/null); LASTA=${1:-}; LASTS=${2:-}; LASTM=${3:-}
    case "$LASTA" in ''|*[!0-9]*) LASTA=0 ;; esac
    if [ -n "$LASTS" ] && [ "$LASTM" = "$MET" ]; then   # v6.4：上次提醒和这次同口径——节省率再高 10 个百分点以上才再提（ScienceClaw 方案；Eric 2026-12-05 点名）
      NOW=$(tenths "$SAV"); WAS=$(tenths "$LASTS")
      if [ -n "$WAS" ]; then
        if [ -n "$NOW" ] && [ "$NOW" -ge $((WAS + 100)) ]; then
          :   # 节省率又高了 10 个百分点以上：重提
        elif [ "$CNT" -ge $((LASTA + 30)) ]; then
          :   # v6.6 防静音：判定没变也每 30 个请求重提一次（上一棒只提过一次、模型没接力就永远听不到，跑到 324K 卡死）
        else
          return 0
        fi
      else                     # 标记第 2 段认不出（被改坏、只写了一半）：当它不存在，照下面隔 10 个请求，提醒时把标记写好（第 12 棒终审：不然接力提醒永远哑）
        [ "$CNT" -ge $((LASTA + 10)) ] || return 0
      fi
    else                       # 没有第 2 段、或口径不同（旧两段标记／S↔SS）：隔 10 个请求（v6.3）
      [ "$CNT" -ge $((LASTA + 10)) ] || return 0
    fi
  fi
  [ -n "$MAIL" ] || { printf '%s %s %s\n' "$CNT" "$SAV" "$MET" > "$MARKER" 2>/dev/null; printf '%s' "$CNT" > "$STATE_DIR/$SID.softlimit" 2>/dev/null; }   # 有信的那轮提醒顺延，标记不前进；观察区标记一并写上：接力提醒提过之后不再打观察区提醒（第 12 棒终审：15 万档换档时判定会从接力退回观察，两条提醒背靠背互相矛盾）
  if [ "$V" = soft ]; then   # v6.5：软接力——同对话压缩，不开新对话
    printf '{"additionalContext":"【会话到线·软接力】比账结果：同对话压缩接力比开新对话省（见下）。做完手头这一步并验证完，到自然边界做一次压缩 pass：①状态文件字段级增量更新（第 2、3 节写实，第 1/4/5 节至多照抄契约，不整篇重写）；②按遗忘预算清单自答；③运行 python3 ~/.zcode/hooks/handoff_card.py soft --session 本会话ID --state 状态文件，看到 SOFT-OK 才算提交；④同对话继续，此后以这份文件为工作依据、压缩前的内容不必重读。这不是任务收尾，不缩减范围、不降质量。用户当次明确说过在本会话做完的，以用户为准，把数字用一句话报给他后继续。压缩连续两次 FAIL 或命中回退条件（任务分叉／会话被污染／模型·权限·工具集变了／长期暂停后恢复／状态包逼近预算）才硬接力开新对话。%s"}' "$(esc_body)"
  else
    printf '{"additionalContext":"【会话到线·自动裁量】比账结果：接力比继续省（见下）。做完手头这一步并验证完，到自然边界就按到线流程交接（状态文件→relay→照脚本打印的接力指令做）；这不是任务收尾，不缩减范围、不降质量。用户当次明确说过在本会话做完的，以用户为准，把两组数字用一句话报给他后继续。%s"}' "$(esc_body)"
  fi
  return 0 ;;
observe)
  SOFTMARKER="$STATE_DIR/$SID.softlimit"
  LOCAL=0; case "$PROV" in local*) LOCAL=1 ;; esac   # v6.6③：本地模型会话观察区也不走防骚扰抑制（同 relay|soft）
  [ "$LOCAL" -eq 0 ] && [ -f "$SOFTMARKER" ] && return 0
  [ -n "$MAIL" ] || printf '%s' "$CNT" > "$SOFTMARKER" 2>/dev/null   # 有信的那轮提醒顺延，标记不前进
  printf '{"additionalContext":"【会话用量·观察区】经济性提示，不是收尾指令。接力在中位情形下可能已经更省，但保守情形还不够。照常做任务：不缩减范围、不降质量、不提前总结；做完一步到达自然边界时比账会重算，判接力才换。用一句话把下面两组数字报给用户。%s"}' "$(esc_body)"
  return 0 ;;
esac
return 0    # continue／startup／nodata／认不出的判定：什么都不打印
}


NOTICE=$(limits_body)
if [ -n "$MAIL" ]; then printf '%s\n' "$MAIL"; elif [ -n "$NOTICE" ]; then printf '%s\n' "$NOTICE"; fi
exit 0
