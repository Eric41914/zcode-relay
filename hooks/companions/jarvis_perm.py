#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""给了吗权限钩子（ZCode 的 PermissionRequest 事件）。

ZCode 每次要向用户申请权限时调用本脚本（stdin = 钩子输入 JSON）。流程：
1. 读 session_id / tool_name / tool_input / cwd / permission_mode
2. 查策略 ~/.zcode/jarvis/policy.json（对话级 › 项目级 › 默认「逐次询问」）
   Bash 命令是破坏性命令（rm -rf、强推、抹盘、关机……；清单只有一份，在接力钩子 handoff_card.py 的 is_dangerous）→ 一律问 Eric：
   对话是完全访问、策略是 full 也不自动放行；策略 deny 照旧拒绝（Eric 2026-11-30：「破坏型命令，就是破坏型的指令，还有行为都是要问我一下的，其他的无所谓。」）
   full    完全访问：直接放行
   deny    全部拒绝：直接拒绝
   confirm 变更前确认：只读工具 / 只读命令放行，其余交给桌宠询问
3. 桌宠在线（心跳 25 秒内）→ 把申请写到 perm/req/<id>.json，等桌宠把裁决写到 perm/rep/<id>.json
   （最多 540 秒，给钩子超时留 60 秒余量）
   桌宠不在线 / 等超时 / 申请被桌宠撤回 → 不输出任何决策，交回 ZCode 自己的审批界面
   （12-10 权限线：走到这一步的只剩破坏性命令——非破坏性在前面就放行了，桌宠掉线不再牵连它）
4. 任何异常 → 静默退出 0（不出决策＝照常走原有审批），绝不阻塞对话

手工测试（不影响真实状态目录）：
  echo '{"session_id":"sess_x","tool_name":"Bash","tool_input":{"command":"ls"},"cwd":"/tmp"}' \
    | JARVIS_STATE=/tmp/jarvis-test python3 jarvis_perm.py
"""
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import time
import uuid

HOME = os.path.expanduser("~")
STATE = os.environ.get("JARVIS_STATE") or os.path.join(HOME, ".zcode", "jarvis")
REQ_DIR = os.path.join(STATE, "perm", "req")
REP_DIR = os.path.join(STATE, "perm", "rep")
POLICY = os.path.join(STATE, "policy.json")
LOCK = os.path.join(STATE, "policy.lock")
HEART = os.path.join(STATE, "heartbeat")
LOG = os.path.join(STATE, "perm.log")
TASKS_DB = os.environ.get("JARVIS_TASKS_DB") or os.path.join(HOME, ".zcode/v2/tasks-index.sqlite")
CLI_DB = os.path.join(HOME, ".zcode/cli/db/db.sqlite")
MAX_WAIT = 540
HEARTBEAT_TTL = 25
FULL_ACCESS_MODES = {"yolo", "bypassPermissions", "full-access", "fullAccess", "auto"}   # 对话本身就是完全访问：不弹提示，直接放行
PET_GONE_AFTER = 90   # 桌宠掉线超过这么久才把申请交回 ZCode（容忍桌宠短暂重启）
# 破坏性命令要问 Eric（Eric 2026-11-30 原话：「破坏型命令，就是破坏型的指令，还有行为都是要问我一下的，其他的无所谓。」）。
# 清单只有一份：接力钩子 handoff_card.py 的 is_dangerous，这里通过它的 danger 子命令来问。
DANGER_SCRIPT = os.environ.get("JARVIS_DANGER_SCRIPT") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "handoff_card.py")

READ_ONLY_TOOLS = {
    "Read", "Glob", "Grep", "LS", "Search", "TodoRead", "WebSearch", "WebFetch", "TaskOutput",
    "ListProjects", "ListSessions", "ReadSession", "WaitSessions", "ListModels", "CronList",
    "OffPeakList", "CompatListProjects", "CompatListSessions", "CompatReadSession",
    "CompatWaitSessions", "CompatListModels",
}
READ_ONLY_CMDS = {
    "ls", "cat", "head", "tail", "less", "wc", "grep", "egrep", "fgrep", "rg", "ag", "find", "fd",
    "pwd", "echo", "which", "where", "type", "date", "whoami", "uname", "df", "du", "stat", "file",
    "tree", "env", "printenv", "sort", "uniq", "cut", "tr", "diff", "md5", "shasum", "basename",
    "dirname", "realpath", "jq", "sqlite3", "sed", "awk", "git", "true", "false", "test", "sleep",
}
GIT_READ_ONLY = {"status", "log", "diff", "show", "branch", "rev-parse", "remote", "blame", "ls-files", "describe"}
# 命令里出现任何一项就不算只读（宁可多问一次，也不放行有副作用的操作）
MUTATING_MARKERS = (
    ">", "|", "&&", "||", ";", "`", "$(", "rm ", "mv ", "cp ", "mkdir", "touch ", "chmod", "chown",
    "sudo", "tee ", "xargs", "eval", "git push", "git commit", "git reset", "git checkout", "git add",
    "git pull", "git fetch", "git merge", "git rebase", "git stash", "pip ", "brew ", "npm ", "npx ",
    "kill", "pkill", "launchctl", "defaults write", "osascript", "open ", "sed -i", "sh -c", "bash -c",
    "python", "node ", "curl", "wget", "ln ", "dd ", "truncate", "install ", "ditto", "rsync", "tar ",
    "zip ", "unzip", "shutdown", "reboot", "chmod", "openssl", "-delete", "-exec", "-unlink",
    "rmdir ", "shred", ".shell", ".system", "git clean", "git switch", "git restore", "git apply",
    "git tag", "git worktree", "git clone", "git init", "git config",
)


def is_dangerous_cmd(cmd):
    """这条命令是不是破坏性命令（rm -rf、强推、抹盘、关机……）。清单只有一份：接力钩子 handoff_card.py 的 is_dangerous，
    通过它的 danger 子命令来问。脚本坏了、取不到 → 当作不是（照原流程），不阻塞对话。"""
    py = os.environ.get("HANDOFF_PY") or shutil.which("python3") or "/usr/bin/python3"
    try:
        r = subprocess.run([py, DANGER_SCRIPT, "danger"], input=cmd, capture_output=True, text=True, timeout=10)
    except Exception:
        return True   # 判不了按危险处理：宁可多问，不能把破坏性放过去（权限线 2026-12-10）
    if r.returncode != 0 or (r.stdout.strip() != "" and r.stdout.strip() != "dangerous"):
        return True   # 脚本崩了（缺文件、语法错 → 退出码非 0）或输出认不出 → 按危险处理；12-10 沙箱实测旧写法把这种当「不是」
    return r.stdout.strip() == "dangerous"


def log(text):
    try:
        with open(LOG, "a", encoding="utf-8") as f:
            f.write("%s %s\n" % (time.strftime("%F %T"), text))
    except OSError:
        pass


def allow():
    return {"behavior": "allow"}


def deny(message):
    return {"behavior": "deny", "interrupt": False, "message": message}


def emit(decision):
    if decision is not None:
        sys.stdout.write(json.dumps({"hookSpecificOutput": {
            "hookEventName": "PermissionRequest", "decision": decision}}, ensure_ascii=False))
    sys.stdout.flush()


def pet_alive():
    try:
        return time.time() - os.path.getmtime(HEART) <= HEARTBEAT_TTL
    except OSError:
        return False


def with_lock(fn):
    """policy.json 的进程间互斥（桌宠和钩子都会写）；拿不到锁 2 秒后照常执行。"""
    locked = False
    for _ in range(40):
        try:
            os.mkdir(LOCK)
            locked = True
            break
        except FileExistsError:
            time.sleep(0.05)
        except OSError:
            break
    try:
        return fn()
    finally:
        if locked:
            try:
                os.rmdir(LOCK)
            except OSError:
                pass


def load_policy():
    try:
        with open(POLICY, encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save_policy(data):
    tmp = POLICY + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    os.replace(tmp, POLICY)


def policy_for(sid, pid):
    data = load_policy()
    return ((data.get("sessions") or {}).get(sid)
            or ((data.get("projects") or {}).get(pid) if pid else None)
            or "ask")


def set_session_policy(sid, mode):
    data = load_policy()
    data.setdefault("sessions", {})[sid] = mode
    save_policy(data)


def parent_of(sid):
    """子代理会话认它的父会话。"""
    if "subagent" not in sid:
        return sid
    try:
        c = sqlite3.connect("file:%s?mode=ro" % CLI_DB, uri=True, timeout=2)
        r = c.execute("SELECT COALESCE(parent_id,'') FROM session WHERE id=?", (sid,)).fetchone()
        c.close()
        return r[0] if r and r[0] else sid
    except Exception:
        return sid


def index_mode(sid):
    """桌面端索引里记的对话模式（界面上显示的就是它）。"""
    try:
        c = sqlite3.connect("file:%s?mode=ro" % TASKS_DB, uri=True, timeout=2)
        r = c.execute("SELECT mode FROM tasks WHERE task_id=?", (sid,)).fetchone()
        c.close()
        return str(r[0]) if r and r[0] else ""
    except Exception:
        return ""


def lookup(sid, cwd):
    """返回 (项目ID, 项目名, 对话标题)。"""
    pid, pname, title = "", "", ""
    try:
        c = sqlite3.connect("file:%s?mode=ro" % TASKS_DB, uri=True, timeout=2)
        r = c.execute(
            "SELECT t.project_id, COALESCE(p.name,''), t.title FROM tasks t "
            "LEFT JOIN projects p ON p.project_id=t.project_id WHERE t.task_id=?", (sid,)).fetchone()
        if r:
            pid, pname, title = r[0] or "", r[1] or "", r[2] or ""
        if not pname and cwd:
            r = c.execute(
                "SELECT p.name FROM projects p JOIN project_roots r ON r.project_id=p.project_id "
                "WHERE r.root_path=? AND p.deleted=0 LIMIT 1", (cwd,)).fetchone()
            if not r:
                # 无界面新建的对话还没进索引：按工作目录反查项目
                r = c.execute(
                    "SELECT COALESCE(p.name,'') FROM tasks t JOIN projects p ON p.project_id=t.project_id "
                    "WHERE t.workspace_path=? AND p.deleted=0 LIMIT 1", (cwd,)).fetchone()
            if r:
                pname = r[0] or ""
        c.close()
    except Exception:
        pass
    return pid, pname, title


def cmd_is_read_only(cmd):
    s = cmd.strip()
    if not s or "\n" in s:
        return False
    if any(m in s for m in MUTATING_MARKERS):
        return False
    toks = s.split()
    head = toks[0]
    if head == "git":
        return len(toks) > 1 and toks[1] in GIT_READ_ONLY
    if head == "sqlite3":
        return "mode=ro" in s
    if head == "sed":
        return "-n" in toks and "-i" not in s
    return head in READ_ONLY_CMDS


def is_read_only(tool, tool_input):
    if tool in READ_ONLY_TOOLS:
        return True
    if tool == "Bash" and isinstance(tool_input, dict) and isinstance(tool_input.get("command"), str):
        return cmd_is_read_only(tool_input["command"])
    return False


def summarize(tool, tool_input):
    def s(v):
        return v if isinstance(v, str) else json.dumps(v, ensure_ascii=False)

    if not isinstance(tool_input, dict):
        return str(tool_input)[:240]
    if tool == "Bash":
        return s(tool_input.get("command", tool_input))
    if tool in ("Write", "Edit"):
        path = s(tool_input.get("file_path", ""))
        body = s(tool_input.get("content", tool_input.get("new_string", "")))[:80]
        return path + ("\n  " + body if body else "")
    if tool == "Read":
        return s(tool_input.get("file_path", ""))
    if tool == "WebFetch":
        return s(tool_input.get("url", ""))
    if tool == "Agent":
        return s(tool_input.get("description", tool_input.get("prompt", "")))[:160]
    return s(tool_input)[:240]


def ask_pet(sid, tool, summary, pname, title, cwd, mode):
    if not pet_alive():
        log("skip sid=%s tool=%s 桌宠不在线" % (sid, tool))
        return
    rid = uuid.uuid4().hex[:12]
    req_path = os.path.join(REQ_DIR, rid + ".json")
    rep_path = os.path.join(REP_DIR, rid + ".json")
    payload = {"id": rid, "session": sid, "tool": tool, "summary": summary, "project": pname,
               "title": title, "cwd": cwd, "mode": mode, "ts": time.time(), "pid": os.getpid()}
    try:
        os.makedirs(REQ_DIR, exist_ok=True)
        os.makedirs(REP_DIR, exist_ok=True)
        with open(req_path + ".tmp", "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False)
        os.replace(req_path + ".tmp", req_path)
    except OSError as e:
        log("write-fail %s" % e)
        return
    log("ask id=%s sid=%s tool=%s proj=%s" % (rid, sid, tool, pname))
    deadline = time.time() + MAX_WAIT
    outcome = "timeout"
    dead_since = None
    while time.time() < deadline:
        if os.path.exists(rep_path):
            decision = ""
            try:
                with open(rep_path, encoding="utf-8") as f:
                    decision = str(json.load(f).get("decision") or "")
            except (OSError, ValueError):
                pass
            if decision == "allow":
                outcome = "allow"
                emit(allow())
            elif decision == "deny":
                outcome = "deny"
                emit(deny("你点了「拒绝」"))
            elif decision in ("confirm", "full"):
                outcome = decision
                with_lock(lambda: set_session_policy(sid, decision))
                emit(allow())
            else:
                outcome = "bad:" + decision
            break
        if not os.path.exists(req_path):
            outcome = "handed-over"
            break
        if pet_alive():
            dead_since = None
        elif dead_since is None:
            dead_since = time.time()
        elif time.time() - dead_since > PET_GONE_AFTER:
            outcome = "pet-gone"
            break
        time.sleep(0.2)
    for p in (rep_path, req_path):
        try:
            os.remove(p)
        except OSError:
            pass
    log("done id=%s outcome=%s" % (rid, outcome))


def main():
    try:
        raw = sys.stdin.read()
    except Exception:
        return
    try:
        data = json.loads(raw)
    except ValueError:
        return
    if not isinstance(data, dict):
        return
    tool = str(data.get("tool_name") or "")
    sid = str(data.get("session_id") or "")
    if not tool or not sid:
        return
    tool_input = data.get("tool_input")
    cwd = str(data.get("cwd") or "")
    mode = str(data.get("permission_mode") or data.get("mode") or "")
    # 破坏性命令要问 Eric（Eric 2026-11-30：「破坏型命令，就是破坏型的指令，还有行为都是要问我一下的，其他的无所谓。」）：下面几处自动放行都跳过它，走到 ask_pet（桌宠不在线就交回 ZCode 自己的审批界面）
    danger = tool == "Bash" and isinstance(tool_input, dict) and is_dangerous_cmd(str(tool_input.get("command") or ""))
    if danger:
        log("danger sid=%s tool=%s" % (sid, tool))
    if not danger:
        # 权限只有破坏性才问（Eric 2026-12-09：「弹权限只有在破坏性行为的时候才弹权限，然后问我。」；
        # 2026-12-10 重申「除了破坏性的权限类的不要问我」）：非破坏性调用一律放行，只有「全部拒绝」的对话照旧拒。
        # 桌宠只裁破坏性命令；桌宠不在线也不再把非破坏性交回审批界面（12-10 18:47~19:40 桌宠掉线，非破坏性被交回审批 35 次）。
        psid = parent_of(sid)   # 子代理按父会话查策略：父会话设了「全部拒绝」，子代理也拒（审核 R-01）
        pid, pname, title = lookup(psid, cwd)
        policy = with_lock(lambda: policy_for(psid, pid))
        if policy == "deny":
            log("auto-deny sid=%s tool=%s" % (sid, tool))
            emit(deny("给了吗：这个对话设的是「全部拒绝」"))
            return
        log("auto-allow(non-dangerous) sid=%s tool=%s" % (sid, tool))
        emit(allow())
        return
    if mode in FULL_ACCESS_MODES and not danger:
        log("auto-allow(mode=%s) sid=%s tool=%s" % (mode, sid, tool))
        emit(allow())
        return
    sid = parent_of(sid)
    pid, pname, title = lookup(sid, cwd)
    # 运行时没报出模式（default／空）时看桌面端索引：界面上是完全访问的对话也不弹
    imode = index_mode(sid)
    if mode in ("", "default", "unknown") and imode in FULL_ACCESS_MODES and not danger:
        log("auto-allow(index=%s) sid=%s tool=%s" % (imode, sid, tool))
        emit(allow())
        return
    policy = with_lock(lambda: policy_for(sid, pid))
    if policy == "full" and not danger:
        log("auto-allow(full) sid=%s tool=%s" % (sid, tool))
        emit(allow())
        return
    if policy == "deny":
        log("auto-deny sid=%s tool=%s" % (sid, tool))
        emit(deny("给了吗：这个对话设的是「全部拒绝」"))
        return
    if policy == "confirm" and not danger and is_read_only(tool, tool_input):
        log("auto-allow(confirm, read-only) sid=%s tool=%s" % (sid, tool))
        emit(allow())
        return
    try:
        ask_pet(sid, tool, summarize(tool, tool_input), pname, title, cwd, mode)
    except Exception as e:   # 兜底：绝不让钩子把对话卡死
        log("ask-pet-fail %r" % (e,))


if __name__ == "__main__":
    try:
        main()
    except Exception:
        pass
