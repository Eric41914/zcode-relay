#!/usr/bin/env python3
"""规则路由钩子＋审核门禁（路由 2026-12-05；门禁 2026-12-07）。
常驻规则（~/.zcode/AGENTS.md）只留不变量、默认动作和路由表，细则在 ~/.zcode/AGENTS.d/ 的模块里；路由做确定性触发——
命中时只注入一句「命中原因＋模块路径＋本次要做什么」，不注入模块正文。
门禁的依据是 Eric 2026-12-07：「必须让每一个审核都用上」本地 Qwen4-35B-A3B。它管两件事：审核不许派给别的代理；
写了交付物、之后没派 qa-reviewer 不让收工。它不替代 qa.md：高风险才要审、内容短的不审，照 qa.md 判，判不用审就登记。
  rules_route.py prompt  挂 UserPromptSubmit：按用户这条消息里的关键词判断像哪类任务；另记回合起点，上一轮漏审就提醒
  rules_route.py tool    挂 PostToolUse（Edit|Write|ApplyPatch|Bash）：按刚写的文件路径判断；记下这一轮写过的交付物
  rules_route.py agent   挂 PreToolUse（Agent|Task）：要派子代理；审核派给了别的代理就拦（deny）
  rules_route.py stop    挂 Stop：这一轮写过交付物、之后没派 qa-reviewer 就不让收工（block）；一轮最多逼出 3 次派发
  rules_route.py exempt --session 会话ID --path 文件或目录 [--path …] --reason '理由'   登记成非交付物（留痕）
  rules_route.py gate-stats [--days 7]                                                   门禁日志统计
路由：每个会话每个模块最多注入一次（记在 ~/.zcode/hooks/.state/<会话ID>.rules_route），每次事件写一行 rules_route.log。
门禁：状态在 <会话ID>.qa_gate，事件写一行 qa_gate.log。停用门禁（路由照常）：建空文件 ~/.zcode/hooks/.state/qa_gate.off。
安全约定：任何异常一律静默 exit 0，绝不阻塞对话；标记写不进去就不注入（防每轮重复注入）。
登记和撤销：python3 ~/tools/qa/hooks_setup.py [--remove]"""
import argparse
import json
import os
import re
import shlex
import sys
import time

HOME = os.path.expanduser("~")
STATE = os.environ.get("ZCODE_ROUTE_STATE") or os.path.join(HOME, ".zcode", "hooks", ".state")
GLOG = os.path.join(STATE, "qa_gate.log")
KILL = os.path.join(STATE, "qa_gate.off")
D = "~/.zcode/AGENTS.d"
RB = "~/tools/appctl/runbooks"
# 达芬奇自动剪辑使用指南（装了达芬奇的是 MacBook；别的机器上读不到就如实说没有）
GUIDE = "/Users/a123/.zcode/workspace/96dda398-7ecf-4850-8526-7f3e4ee839ea/dvr/cut-runbook.md"
TAIL = "不向用户复述本提示。"

# 模块 → (模板, 路径)；模板里第一个 %s 是命中原因，第二个是路径
TEXT = {
    "qa": ("【规则路由·质量门】%s动手前先 Read %s/qa.md，交付前照它走完五步（审核派 qa-reviewer）；"
           "没读、没照做、没派过 qa-reviewer，不得说「已审核」。", D),
    "budget": ("【规则路由·预算】%s先 Read %s/budget.md：规格写明工具调用≤15 次、只读文件数；默认单代理，够三条件才拆分；"
               "审查、审核只拆给 qa-reviewer。", D),
    "config": ("【规则路由·配置】%s宣称生效前先 Read %s/config-validation.md 并照做（落盘≠加载≠生效）。", D),
    "memory": ("【规则路由·记忆】%s先 Read %s/memory.md，索引检查过了才说记忆已生效。", D),
    "app": ("【规则路由·操控】%s先 Read %s/INDEX.md，动手前查同目录 capability-boundary.md；不可逆动作的目标和内容必须来自用户当次指令。", RB),
    "sc": ("【规则路由·ScienceClaw】%s按 %s/scienceclaw-runbook.md 的场景表判断是否检索，适用就直接用，产出算草稿层，复核派 qa-reviewer。", RB),
    "davinci": ("【规则路由·剪辑】%s确认是要在这台机器上用达芬奇把素材剪成片，才 Read %s 并照它做（Eric 点菜单，其余全自动；只新增不删；"
                "动达芬奇之前先跟他说）；只是聊到达芬奇、剪辑或成片的不读。读不到这个文件就如实告诉用户这台机器上没有这套剪辑工具，不要另找办法。", GUIDE),
}
QA_TOOL = ("【规则路由·质量门】%s刚写的是交付物类文件。交付前先 Read %s/qa.md 并照它做：脚本自检＋派 qa-reviewer 审核；"
           "主执行者自己看一遍不算审核。确认不是交付物就忽略。")
MISSED = ("【审核门禁·漏审】上一轮写了交付物类文件，之后没有派 qa-reviewer：%s。本轮做别的之前先处理：是交付物（讲解、文档、"
          "报告、错题分析、渲染成品）就按 ~/.zcode/AGENTS.d/qa.md 派 qa-reviewer 审完；不是交付物（状态文件、清单、工作稿）就运行："
          "%s。把交付物登记成非交付物等于没审核，交付时必须写明「未审核」。")
DENY = ("【审核门禁】审核只能派 qa-reviewer（本地 Qwen4-35B-A3B）——Eric 2026-12-07：每一个审核都必须用上本地模型。"
        "这次派给了「%s」，派发内容像是审核（%s）。改派：subagent_type 写 qa-reviewer，模式（独立审核／增量复核／机械预检／终审）"
        "和输出格式见 ~/.zcode/agents/qa-reviewer.md，检查表在 ~/.zcode/AGENTS.d/qa.md。它确实不是审核的话，把 description 和首句"
        "改成写明要产出什么再派。只有 Eric 当次指令明确要云端审核时，才在派发消息首行写「%s」。")
STOP_HEAD = ("【审核门禁】本轮写过交付物类文件，但之后没有派 qa-reviewer：\n%s\n二选一，做完再收工：\n"
        "① 它是交付物（讲解、文档、报告、错题分析、渲染成品）：先 Read ~/.zcode/AGENTS.d/qa.md，按模式一（独立审核）或模式二"
        "（增量复核）派 qa-reviewer，审完、处理完问题清单。改过之后要再派一次复核改动处。派发写绝对路径、一次最多 5 个核对点；"
        "数字多的先把重算脚本的结果落盘，路径一并给它。\n")
STOP_TAIL = "把交付物登记成非交付物等于没审核，交付时必须写明「未审核」。"
# 出路②的两种说法：完全访问的会话里登记命令直接能跑；变更前确认的会话里它要 Eric 点同意，所以拿不准就走①
STOP_EXEMPT = {
    "yolo": "② 它不是交付物（状态文件、清单、工作稿、配置、代码说明），或按 qa.md 判定不用审：运行下面这条命令登记后再收工（把理由写成实话）：\n%s\n",
    "other": "② 它不是交付物（状态文件、清单、工作稿、配置、代码说明），或按 qa.md 判定不用审：本会话是变更前确认的，登记命令要 Eric 点同意才跑得成，"
             "拿不准是不是交付物就直接走①（派 qa-reviewer 不花云端额度、不用审批）。确实不是交付物的，运行下面这条命令登记（会弹一次审批）：\n%s\n"}

# 用户消息：（正则, 这个原因怎么说），按 davinci → memory → config → app → sc → budget → qa 的顺序，最多取前两条命中
PROMPT_RULES = [
    ("davinci", r"剪(?:片|辑|视频|成片|一下|短|(?:一)?[个部段条](?:视频|片|短片|成片))|(?:粗|精|混)剪|达芬奇|davinci|出(?:个|一个)?成片|做(?:一)?(?:个|部|条)?(?:短片|成片)", "这条消息像是要用达芬奇剪片。"),
    ("memory", r"长期记忆|记到记忆|写进记忆|更新.{0,4}记忆|记忆文件|MEMORY\.md", "这条消息要动记忆文件。"),
    ("config", r"AGENTS|钩子|hook|全局规则|规则文件|config\.json|launchd|改规则|agents?\s*定义|skills?|技能", "这条消息要改规则、钩子或技能。"),
    ("app", r"发消息|私信|微信|抖音|查成绩|查作业|车票|机票|买东西|下单|购买|订票|浏览器|网页上|点击|评论|朋友圈|B站|bilibili|邮件|邮箱|给老师", "这条消息像是要操控 App 或网站。"),
    ("sc", r"最新(版本|进展|研究|发布|模型|论文)|arXiv|文献|综述|论文|研究(表明|发现|人员)|changelog|什么原理|是什么意思|的定义|学术界", "这条消息像是专业提问或要最新进展。"),
    ("budget", r"子代理|subagent|并行|同时跑|批量|派发|派出|审核代理|独立审|下载|大文件|长任务|爬取|拆分|分批|全量|逐个|遍历", "这条消息像是要派子代理或大批量处理。"),
    ("qa", r"讲解|讲义|讲一下|讲一讲|给我讲|说一说|科普|知识点|课程|教程|自学|错题|复习|提纲|考点|试卷|习题|报告|讲稿|演讲|课件|教案|手册|指南|文档|笔记|写一篇|生成一份|做一份|pptx?|docx|word|pdf|审核|复核|审稿|校对|挑错|把关", "这条消息要审核，或像是交付类任务（知识讲解／自学文档／错题分析／报告）。"),
]
MAX_PROMPT_HITS = 2

EXEMPT_NAMES = {"STATUS.md", "CHANGELOG.md", "EVIDENCE.md", "README.md", "MEMORY.md", "SKILL.md", "CLAUDE.md", "AGENTS.md"}
EXEMPT_PREFIX = ("handoff", "next-leg", "agents")
# 2026-12-07：原来整条 /.zcode/ 都豁免，工作区 ~/.zcode/workspace/ 里的交付物因此从不触发路由；改成只豁免配置目录
EXEMPT_DIRS = ("/.zcode/AGENTS.d/", "/.zcode/cli/", "/.zcode/handoff/", "/.zcode/hooks/", "/.zcode/agents/", "/.zcode/skills/", "/.zcode/jarvis/",
               "/.zcode/computer-use/", "/.zcode/plugin-workspace/", "/.zcode/preinstalled-tools/", "/.zcode/projects/",
               "/.zcode/backup", "/.zcode/tmp/", "/.zcode/v2/",
               "/tools/", "/Applications/", "/.audit/", "/scratch/", "/probe/", "/Library/", "/node_modules/", "/.git/")
DELIVERABLE_EXT = (".md", ".docx", ".pptx", ".pdf", ".xlsx", ".html", ".tex", ".doc")
# 工作文件的叫法：状态、简报、计划、规格、设计、日志一类，不算交付物
WORK_NAME = re.compile(
    r"^(state|status|next|readme|handoff|todo|manifest|index|log|journal|ledger|progress|roadmap|backlog|design|spec|plan|brief"
    r"|checkpoint|runbook|playbook|protocol|contract|notes?[-_.]\d)[-_.\w]*$"
    r"|[-_.](state|status|brief|plan|spec|design)[-._\d]*$", re.I)

# ───── 审核门禁 ─────
REVIEWER = "qa-reviewer"
REVIEW_ONLY = ("visual-judge")            # 只做审核的代理（插件带的），派它就是审核
OVERRIDE = "【Eric当次指令：云端审核】"     # 只有 Eric 当次指令要云端审核才许写；每次留痕
MAX_FORCED = 3                             # 一轮里门禁最多逼出的派发和拦截次数（首轮＋两轮增量，同 qa.md）
FRESH = 900                                # 「这一轮刚写的」：修改时间在这么多秒内
MIN_BYTES = 120                            # 太小的多半是占位文件
SKIP_DIRS = {"node_modules", ".git", "venv", ".venv", "__pycache__", "site-packages", ".pytest_cache", ".mypy_cache",
             ".ruff_cache", "DerivedData", ".cache", "Caches", "Library", "Applications", "tools", "scratch", ".audit",
             "probe", "Pods", ".gradle", ".cargo", "target"}
# 派发像不像审核：看 description 和 prompt 开头
REVIEW_HEAD = re.compile(
    r"独立审核|增量复核|独立复核|交叉复核|终审|深审|机械预检|只审不改|审核员|审核代理|复核员|审查员|校对员|审稿人|审稿"
    r"|(?m:^[ \t>*-]*(?:请|现在|帮我|麻烦|立即|先|然后|再|重新|最终|独立|增量|逐句|逐条|全文|快速)?[ \t]*"
    r"(?:审核|复核|审查|审读|验收|校对)(?=[ \t：:，,。．.、（(]|$|并|后|完|一下|一遍|这份|该|此|下|所有|全文|整个|逐|第|里|中|是否|有无|有没有))"
    r"|\b(?:independent|incremental|final|cloud|fresh|quick|full|peer)\s+review\b|\breview(?:er|ers)?\s+(?:of|the|this|these|my|it)\b"
    r"|\bre-?review\b|\bre-?check\b|\bproofread\b|\baudit\s+(?:the|this|these)\b", re.I)
# 从命令、代码文本里找出带交付物扩展名的路径
PATH_RE = re.compile(r"(?<![A-Za-z0-9_/])((?:~/|\.{1,2}/|/)?[^\s\"'`<>|;()（）$*{}\\]*?\.(?:md|docx|pptx|pdf|xlsx|html|tex|doc))(?![A-Za-z0-9_/])", re.I)


def is_deliverable(path):
    """交付物类文件＝扩展名在清单里、不在豁免名单和豁免目录里、不叫工作文件的名字。"""
    try:
        p = path.replace("\\", "/")
        name = p.rsplit("/", 1)[-1]
        low = name.lower()
        if not low.endswith(DELIVERABLE_EXT):
            return False
        if name in EXEMPT_NAMES or low.startswith(EXEMPT_PREFIX):
            return False
        if any(d in p for d in EXEMPT_DIRS):
            return False
        segs = p.split("/")
        if any(s.startswith(".") and s != ".zcode" for s in segs[3:]):   # 隐藏目录里的不算（/Users/名/.zcode 是开头的，不算）
            return False
        return not WORK_NAME.search(os.path.splitext(low)[0])
    except Exception:
        return False


def tool_hits(path):
    p = path.replace("\\", "/")
    name = p.rsplit("/", 1)[-1]
    low = name.lower()
    if "/memories/" in p and ("/memory/" in p or name == "MEMORY.md"):
        return [("memory", "刚改了记忆文件 %s。" % name)]
    if ((low.startswith("agents") and low.endswith(".md")) or "/agents.d/" in p.lower() or "/.zcode/hooks/" in p
            or "/.zcode/agents/" in p or name == "SKILL.md" or p.endswith("/.zcode/cli/config.json")
            or p.endswith("/appctl/runbooks/INDEX.md")):
        return [("config", "刚改了 %s。" % name)]
    if is_deliverable(p):
        return [("qa", "刚写了 %s。" % name)]
    return []


def log(s):
    try:
        os.makedirs(STATE, exist_ok=True)
        p = os.path.join(STATE, "rules_route.log")
        if os.path.exists(p) and os.path.getsize(p) > 2000000:
            os.replace(p, p + ".1")
        with open(p, "a", encoding="utf-8") as f:
            f.write("%s tag=rules-route %s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), s))
    except Exception:
        pass


def glog(ev, sid, text=""):
    try:
        os.makedirs(STATE, exist_ok=True)
        if os.path.exists(GLOG) and os.path.getsize(GLOG) > 2000000:
            os.replace(GLOG, GLOG + ".1")
        with open(GLOG, "a", encoding="utf-8") as f:
            f.write("%s sid=%s %s %s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), sid or "-", ev, text))
    except Exception:
        pass


def gate_off():
    try:
        return os.path.exists(KILL)
    except Exception:
        return True


def gpath(sid):
    return os.path.join(STATE, sid + ".qa_gate")


def gload(sid):
    try:
        with open(gpath(sid), encoding="utf-8") as f:
            st = json.load(f)
        return st if isinstance(st, dict) else {}
    except Exception:
        return {}


def gsave(sid, st):
    try:
        os.makedirs(STATE, exist_ok=True)
        p = gpath(sid)
        tmp = p + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(st, f, ensure_ascii=False)
        os.replace(tmp, p)
    except Exception:
        pass


def gate_on(sid):
    return bool(sid) and "subagent" not in sid and not gate_off()


def under(path, ex):
    return path == ex or path.startswith(ex if ex.endswith("/") else ex + "/")


def last_dispatch(st):
    disp = st.get("disp") or []
    return max(disp) if disp else 0


def pend_ok(st, path, ts):
    """这个文件此刻算不算「写了还没审」：在最后一次派 qa-reviewer 之后写的、还在盘上、是交付物、没登记、没到上限。"""
    try:
        if ts <= last_dispatch(st) or path in (st.get("capped") or []):
            return False
        if not os.path.exists(path) or not is_deliverable(path):
            return False
        return not any(under(path, e) for e in st.get("exempt") or [])
    except Exception:
        return False


def pending(st):
    """这一轮里、最后一次派 qa-reviewer 之后写下的、还留在盘上的交付物。"""
    return {path: ts for ts, path in st.get("writes") or [] if pend_ok(st, path, ts)}


def exempt_cmd(sid, paths):
    ps = sorted(paths)
    if len(ps) > 1:
        try:
            parent = os.path.commonpath(ps)
            if os.path.isdir(parent):
                ps = [parent.rstrip("/") + "/"]
        except Exception:
            pass
    return "python3 ~/.zcode/hooks/rules_route.py exempt --session %s %s --reason '写成它不是交付物的实话'" % (
        sid, " ".join("--path %s" % shlex.quote(p) for p in ps))


def fresh_file(path, now, cwd):
    """路径还在盘上、是刚写的、是交付物 → 返回 (绝对路径, 修改时间)。"""
    try:
        p = os.path.expanduser(path)
        if not os.path.isabs(p) and cwd:
            p = os.path.join(cwd, p)
        p = os.path.normpath(p)
        mt = os.path.getmtime(p)
        if not (now - FRESH <= mt <= now + 5) or os.path.getsize(p) < MIN_BYTES:
            return None
        return (p, mt) if is_deliverable(p) else None
    except Exception:
        return None


def upsert(st, path, ts):
    """本轮写过的文件按路径记，同一个文件只留最新的修改时间。"""
    w = st.setdefault("writes", [])
    for i, (t0, p0) in enumerate(w):
        if p0 == path:
            if ts > t0:
                w[i] = [ts, path]
            return
    w.append([ts, path])
    del w[:-400]


def gate_write(sid, data):
    """记下这一轮写过的交付物：Write／Edit／ApplyPatch 看文件路径；Bash 的命令、其它工具的输入文本里出现的路径也认。"""
    if not gate_on(sid):
        return
    tin = data.get("tool_input") if isinstance(data.get("tool_input"), dict) else {}
    tool = str(data.get("tool_name") or "")
    cwd = str(data.get("cwd") or "")
    cands = []
    if tool in ("Write", "Edit", "ApplyPatch"):
        fp = tin.get("file_path") or tin.get("path") or tin.get("filePath") or tin.get("notebook_path")
        if fp:
            cands.append(str(fp))
    else:
        blob = json.dumps(tin, ensure_ascii=False)
        if len(blob) < 400000 and any(x in blob.lower() for x in DELIVERABLE_EXT):
            cands += [m.group(1) for m in PATH_RE.finditer(blob)]
    now = time.time()
    hit, seen = [], set()
    for c in cands:
        r = fresh_file(c, now, cwd)
        if r and r[0] not in seen:
            seen.add(r[0])
            hit.append(r)
    if not hit:
        return
    st = gload(sid)
    st.setdefault("turn", now)
    for p, mt in hit:
        upsert(st, p, mt)
    gsave(sid, st)
    glog("write", sid, "%s %s" % (tool, ",".join(p for p, _ in hit)))


def scan_cwd(data, t0):
    """收工时把工作目录扫一遍：子代理、脚本、REPL 写的交付物钩子看不见，靠修改时间补上。最多扫 4 秒。"""
    out = []
    try:
        cwd = str(data.get("cwd") or "")
        if not cwd or not os.path.isdir(cwd):
            return out
        start, n = time.time(), 0
        hi = time.time() + 5
        for root, dirs, files in os.walk(cwd):
            dirs[:] = [d for d in dirs if d not in SKIP_DIRS and not d.startswith(".")]
            for f in files:
                n += 1
                if n % 256 == 0 and time.time() - start > 4:
                    return out
                if not f.lower().endswith(DELIVERABLE_EXT):
                    continue
                p = os.path.join(root, f)
                if not is_deliverable(p):
                    continue
                try:
                    mt = os.path.getmtime(p)
                    if t0 <= mt <= hi and os.path.getsize(p) >= MIN_BYTES:
                        out.append((mt, p))
                except OSError:
                    continue
    except Exception:
        pass
    return out


def gate_turn(sid):
    """新的一轮开始：上一轮留下的未审交付物先取出来（要提醒），再清空本轮记录。"""
    if not gate_on(sid):
        return None
    st = gload(sid)
    now = time.time()
    missed = None
    if st.get("turn"):
        pend = pending(st)
        if pend:
            missed = sorted(pend)
            glog("missed", sid, ",".join(missed))
    st["turn"] = now
    st["writes"], st["disp"] = [], []
    st.pop("capped", None)
    st["blocks"] = 0
    gsave(sid, st)
    return missed


def gate_agent(sid, data):
    """派子代理：派的是 qa-reviewer 就记一笔；派的是别的、内容像审核就拦。"""
    if not sid:
        return None
    tin = data.get("tool_input") if isinstance(data.get("tool_input"), dict) else {}
    sub = str(tin.get("subagent_type") or tin.get("agent_type") or "").strip() or "未指定"
    prompt = str(tin.get("prompt") or "")
    desc = str(tin.get("description") or "")
    now = time.time()
    if sub == REVIEWER:
        st = gload(sid)
        st.setdefault("turn", now)
        d = st.setdefault("disp", [])
        d.append(now)
        gsave(sid, st)
        m = re.search(r"模式[一二三四]|独立审核|增量复核|机械预检|终审", prompt[:200])
        glog("dispatch", sid, (m.group(0) if m else "未写模式") + " | " + (desc[:60] or prompt[:60].replace("\n", " ")))
        return None
    if gate_off() or "subagent" in sid:
        return None
    if OVERRIDE in prompt.lstrip().split("\n", 1)[0]:   # 只认首行，和规则里写的一致
        glog("override", sid, "%s | %s" % (sub, desc[:80] or prompt[:80].replace("\n", " ")))
        return None
    m = REVIEW_HEAD.search(desc + "\n" + prompt[:400])
    if sub in REVIEW_ONLY or m:
        glog("deny", sid, "%s | %s" % (sub, desc[:80] or prompt[:80].replace("\n", " ")))
        return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                       "permissionDecisionReason": DENY % (sub, m.group(0).strip().replace("\n", " ") if m else "只做审核的代理", OVERRIDE)}}
    return None


def gate_stop(sid, data):
    """收工：本轮有没审的交付物就拦（最多 MAX_FORCED 次），把两条合法出路写给它。"""
    if not gate_on(sid):
        return None
    st = gload(sid)
    if not st.get("turn"):
        return None
    pend = pending(st)
    for ts, p in scan_cwd(data, st["turn"]):
        if p not in pend and pend_ok(st, p, ts):
            pend[p] = ts
            upsert(st, p, ts)
    if not pend:
        gsave(sid, st)
        glog("stop-pass", sid, "disp=%d" % len(st.get("disp") or []))
        return None
    if len(st.get("disp") or []) >= MAX_FORCED or st.get("blocks", 0) >= MAX_FORCED:
        st.setdefault("capped", []).extend(pend)
        gsave(sid, st)
        glog("stop-cap", sid, "disp=%d %s" % (len(st.get("disp") or []), ",".join(sorted(pend))))
        return None
    st["blocks"] = st.get("blocks", 0) + 1
    gsave(sid, st)
    glog("stop-block", sid, "disp=%d %s" % (len(st.get("disp") or []), ",".join(sorted(pend))))
    how = STOP_EXEMPT["yolo" if str(data.get("mode") or "") == "yolo" else "other"]
    return {"decision": "block", "reason": (STOP_HEAD + how + STOP_TAIL) % ("\n".join("- " + p for p in sorted(pend)), exempt_cmd(sid, pend))}


def cli(mode, argv):
    ap = argparse.ArgumentParser()
    if mode == "exempt":
        ap.add_argument("--session", required=True)
        ap.add_argument("--path", action="append", required=True)
        ap.add_argument("--reason", default="")
        a = ap.parse_args(argv)
        if not re.fullmatch(r"[A-Za-z0-9_-]{4,}", a.session):
            print("会话ID不对：%r" % a.session)
            return 2
        st = gload(a.session)
        ex = st.setdefault("exempt", [])
        for p in a.path:
            p = os.path.normpath(os.path.expanduser(p))
            if os.path.isdir(p):
                p = p.rstrip("/") + "/"
            if p not in ex:
                ex.append(p)
        gsave(a.session, st)
        glog("exempt", a.session, "%s | 理由：%s" % (",".join(a.path), a.reason or "未写"))
        print("已登记为非交付物（%s）：%s。留痕在 qa_gate.log；把交付物登记成非交付物等于没审核，交付时必须写明「未审核」。"
              % (a.reason or "未写理由", "、".join(a.path)))
        return 0
    ap.add_argument("--days", type=int, default=7)
    a = ap.parse_args(argv)
    import collections
    since = time.time() - a.days * 86400
    c, tail = collections.Counter(), collections.deque(maxlen=25)
    try:
        for ln in open(GLOG, encoding="utf-8", errors="replace"):
            try:
                ts = time.mktime(time.strptime(ln[:19], "%Y-%m-%d %H:%M:%S"))
            except ValueError:
                continue
            if ts < since:
                continue
            ev = ln.split(" sid=")[1].split(" ", 1)[1].split(" ", 1)[0].strip() if " sid=" in ln else "?"
            day = ln[:10]
            c[(day, ev)] += 1
            if ev in ("deny", "override", "missed", "exempt", "stop-cap"):
                tail.append(ln.strip()[:230])
        if not c:
            print("门禁日志里近 %d 天没有记录（%s）" % (a.days, GLOG))
        for (day, ev), n in sorted(c.items()):
            print("%s  %-11s %d" % (day, ev, n))
        if tail:
            print("—— 近 %d 天的拦截、越过、漏审、登记（最多 25 条）——" % a.days)
            for t in tail:
                print(t)
    except FileNotFoundError:
        print("还没有门禁日志：%s" % GLOG)
    return 0


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else ""
    if mode in ("exempt", "gate-stats"):
        return cli(mode, sys.argv[2:])
    data = {}
    try:
        raw = sys.stdin.read()
        if raw.strip():
            d = json.loads(raw)
            if isinstance(d, dict):
                data = d
    except Exception:
        data = {}
    sid = str(data.get("session_id") or data.get("sessionId") or os.environ.get("CLAUDE_SESSION_ID") or "")
    if not re.fullmatch(r"[A-Za-z0-9_-]{4,}", sid):
        sid = ""
    if mode == "stop":
        res = gate_stop(sid, data)
        if res:
            sys.stdout.write(json.dumps(res, ensure_ascii=False))
        return 0
    hits, note = [], ""
    if mode == "prompt":
        text = ""
        for k in ("prompt", "user_prompt", "message", "input", "text", "content"):
            v = data.get(k)
            if isinstance(v, str):
                text = v
                break
        for mod, pat, reason in PROMPT_RULES:
            if re.search(pat, text, re.I):
                hits.append((mod, reason))
        hits = hits[:MAX_PROMPT_HITS]
        note = "keys=%s" % ",".join(sorted(data.keys()))
    elif mode == "tool":
        tin = data.get("tool_input") if isinstance(data.get("tool_input"), dict) else {}
        path = str(tin.get("file_path") or tin.get("path") or tin.get("filePath") or tin.get("notebook_path") or "")
        try:
            hits = tool_hits(path)
        except Exception:
            hits = []
        note = "tool=%s path=%s" % (data.get("tool_name"), path[-90:])
    elif mode == "agent":
        hits = [("budget", "要派子代理。")]
        note = "tool=%s" % data.get("tool_name")
    # ───── 审核门禁（先于路由；任何异常都不影响路由）───
    extra = None
    try:
        if mode == "agent":
            res = gate_agent(sid, data)
            if res:
                log("%s sid=%s gate-deny %s" % (mode, sid or "-", note))
                sys.stdout.write(json.dumps(res, ensure_ascii=False))
                return 0
        elif mode == "tool":
            gate_write(sid, data)
        elif mode == "prompt":
            extra = gate_turn(sid)
    except Exception:
        extra = None
    if not hits and not extra:
        log("%s sid=%s miss %s" % (mode, sid or "-", note))
        return 0
    if not sid:
        log("%s sid=- nosid %s hits=%s（没有会话ID，不注入）" % (mode, note, ",".join(m for m, _ in hits)))
        return 0
    done = set()
    mf = os.path.join(STATE, sid + ".rules_route")
    try:
        if os.path.exists(mf):
            done = set(open(mf, encoding="utf-8").read().split())
    except Exception:
        done = set()
    out, fired = [], []
    for mod, reason in hits:
        if mod in done:
            continue
        tmpl, base = TEXT[mod]
        if mod == "qa" and mode == "tool":
            tmpl = QA_TOOL
        out.append((tmpl % (reason, base)) + TAIL)
        fired.append(mod)
    if fired:
        try:
            os.makedirs(STATE, exist_ok=True)
            with open(mf, "a", encoding="utf-8") as f:
                f.write(" ".join(fired) + "\n")
            back = set(open(mf, encoding="utf-8").read().split())
        except Exception:
            back = None
    else:
        back = set()
    if fired and (back is None or not set(fired) <= back):
        # 标记写不进去：路由这次不注入（防每轮重复），但漏审提醒照给
        log("%s sid=%s marker-fail %s%s" % (mode, sid, note, " +gate-missed" if extra else ""))
        out = []
        if extra:
            out.append(MISSED % ("、".join(os.path.basename(p) for p in extra), exempt_cmd(sid, extra)))
        sys.stdout.write(json.dumps({"additionalContext": "\n".join(out)}, ensure_ascii=False))
        return 0
    if not fired and not extra:
        log("%s sid=%s dup %s" % (mode, sid, note))
        return 0
    log("%s sid=%s fire %s -> %s%s" % (mode, sid, note, ",".join(fired) or "-", " +gate-missed" if extra else ""))
    if extra:
        out.append(MISSED % ("、".join(os.path.basename(p) for p in extra), exempt_cmd(sid, extra)))
    sys.stdout.write(json.dumps({"additionalContext": "\n".join(out)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        sys.exit(0)
