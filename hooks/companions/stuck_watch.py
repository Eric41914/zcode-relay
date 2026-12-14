#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""卡死辅助检测（PostToolUse 钩子本体；由 stuck_watch.sh 包一层调用）。

Eric 2026-12-10 当次指令：本地模型遇到困难任务会卡死，卡在同一个问题上两次以后，
自动让 GLM 5.3 Flash 云端模型来辅助；方案经 Eric 批准（A 军师＋B 代工混合、钩子自动提醒）。

做什么：同一会话里「同一工具＋归一化后同参数」的调用连续失败 2 次 → 往会话注入提醒，
让它读 /flash-assist 技能照做（环境/网络类失败让 flash-worker 代跑这一步，思路/参数类只要诊断改法）。
不做什么：不代派（钩子没有建会话的手）、不改任何文件；提醒每会话 24h 内最多 3 次、
间隔至少 10 分钟，防提醒刷屏（预算跨失败轮次保留）；同签名调用成功一次就清计数
（其他工具的成功不打断失败链）。
判定口径：只认结构化失败凭据（is_error／status=error／error 非空／退出码非零），
认不出（缺字段、响应体不是预期形状）当没失败——宁可不报，不误报。
安全约定：任何异常一律静默 exit 0，绝不阻塞对话。
子代理盲区（钩子不在子代理里触发，2026-11-30 实测、12-10 fire.log 复核零条 subagent 记录）：
止损纪律写在 qa-reviewer／flash-worker 代理定义里，不靠本钩子。
沙箱测试可覆盖的环境变量：STUCK_STATE_DIR（状态目录）、STUCK_LOG_PATH（留痕文件）、
STUCK_SKILL_PATH（技能文件路径）、STUCK_PY 由外层 sh 用。
"""
import json
import os
import re
import sys
import time

STATE_DIR = os.environ.get("STUCK_STATE_DIR") or os.path.expanduser("~/.zcode/hooks/.state/stuck")
SKILL_PATH = os.environ.get("STUCK_SKILL_PATH") or os.path.expanduser("~/.zcode/skills/flash-assist/SKILL.md")
LOG_PATH = os.environ.get("STUCK_LOG_PATH") or os.path.expanduser("~/.zcode/hooks/.state/stuck.log")
MAX_REMIND_24H = 3      # 每会话 24h 内最多提醒 3 次（防提醒驱动的循环）
COOLDOWN_SEC = 600      # 两次提醒至少隔 10 分钟
TRIGGER_N = 2           # 连续失败 2 次就提醒（Eric 原话「卡在一个问题上两次」）


def log_line(text):
    try:
        d = os.path.dirname(LOG_PATH)
        if d:
            os.makedirs(d, exist_ok=True)
        with open(LOG_PATH, "a", encoding="utf-8") as f:
            f.write(text + "\n")
        try:
            if os.path.getsize(LOG_PATH) > 65536:
                with open(LOG_PATH, "r", encoding="utf-8", errors="replace") as f:
                    tail = f.readlines()[-200:]
                with open(LOG_PATH, "w", encoding="utf-8") as f:
                    f.writelines(tail)
        except OSError:
            pass
    except Exception:
        pass


def _cred_fail(d):
    """单条响应的失败凭据：is_error／status=error／error 非空／退出码非零，任一即失败。"""
    if d.get("is_error") or d.get("isError"):
        return True
    if str(d.get("status") or "").lower() == "error":
        return True
    if d.get("error"):
        return True
    for k in ("exit_code", "exitCode", "return_code", "returnCode"):
        v = d.get(k)
        if isinstance(v, bool):
            continue
        if isinstance(v, int) and v != 0:
            return True
        if isinstance(v, str) and v.strip().lstrip("-").isdigit() and int(v) != 0:
            return True
    return False


def is_failure(data):
    """失败判定：只认结构化凭据。响应体是 dict／list／str 三种形状都认（同一套凭据）；其余当没失败。"""
    resp = data.get("tool_response")
    if isinstance(resp, dict):
        return _cred_fail(resp)
    if isinstance(resp, list):
        return any(isinstance(b, dict) and _cred_fail(b) for b in resp)
    if isinstance(resp, str):
        return bool(re.search(r'"is_?error"\s*:\s*true|"isError"\s*:\s*true', resp))
    return False


def normalize_input(tool, tin):
    """归一化输入做签名：WebFetch 类只看 url（prompt 每次措辞都会变），其余折叠空白后整体签名。"""
    if tool in ("WebFetch", "mcp__web_reader__webReader"):
        url = tin.get("url")
        if url:
            return tool + "\x00" + re.sub(r"\s+", " ", str(url)).strip()
    if tool == "WebSearch":
        q = tin.get("query")
        if q:
            return tool + "\x00" + re.sub(r"\s+", " ", str(q)).strip()
    out = {}
    for k, v in tin.items():
        out[k] = re.sub(r"\s+", " ", v).strip() if isinstance(v, str) else v
    return tool + "\x00" + json.dumps(out, sort_keys=True, ensure_ascii=False)


def load_state(sid):
    try:
        with open(os.path.join(STATE_DIR, sid + ".json"), "r", encoding="utf-8") as f:
            d = json.load(f)
        if isinstance(d, dict):
            return d
    except Exception:
        pass
    return {}


def save_state(sid, st):
    try:
        os.makedirs(STATE_DIR, exist_ok=True)
        tmp = os.path.join(STATE_DIR, sid + ".json.tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(st, f, ensure_ascii=False)
        os.replace(tmp, os.path.join(STATE_DIR, sid + ".json"))
    except Exception:
        pass


def build_remark(tool, count):
    if os.path.exists(SKILL_PATH):
        return (
            "【卡死辅助】tool=%s 的同一调用已连续失败 %d 次。不要原样重试第 %d 次："
            "读 %s 照做——环境/网络类失败让 flash-worker（GLM 5.3 Flash）代跑这一步，"
            "思路/参数类只要诊断改法；产出按草稿层验证后再用。"
            % (tool, count, count + 1, SKILL_PATH)
        )
    return (
        "【卡死辅助】tool=%s 的同一调用已连续失败 %d 次。不要原样重试第 %d 次："
        "把「目标＋这两次失败的调用和确切报错」派给 flash-worker 子代理（GLM 5.3 Flash）——"
        "环境/网络类失败让它代跑这一步，思路/参数类只要诊断改法；产出按草稿层验证后再用。"
        % (tool, count, count + 1)
    )


def main():
    try:
        raw = sys.stdin.read()
    except Exception:
        return
    try:
        data = json.loads(raw) if raw.strip() else {}
    except Exception:
        return
    if not isinstance(data, dict):
        return
    sid = str(data.get("session_id") or data.get("sessionId") or os.environ.get("CLAUDE_SESSION_ID") or "")
    if not re.fullmatch(r"[A-Za-z0-9_-]{4,}", sid) or "subagent" in sid:
        return
    tool = str(data.get("tool_name") or "")
    tin = data.get("tool_input")
    if not tool or not isinstance(tin, dict) or not tin:
        return
    # 首次事件留一份响应字段形状（每会话一次，核验判定字段在真实载荷里是否存在；见 NOTES）
    mark = os.path.join(STATE_DIR, sid + ".shape")
    if not os.path.exists(mark):
        try:
            os.makedirs(STATE_DIR, exist_ok=True)
            resp = data.get("tool_response")
            keys = sorted(resp.keys()) if isinstance(resp, dict) else (
                "str" if isinstance(resp, str) else type(resp).__name__)
            log_line("%s sid=%s tool=%s shape keys=%s" % (time.strftime("%F %T"), sid, tool, keys))
            with open(mark, "w") as f:
                f.write("")
        except Exception:
            pass
    now = int(time.time())
    st = load_state(sid)
    if not is_failure(data):
        # 成功清零只对「同签名」生效（审核 R-03：其他工具的成功不打断失败链，
        # 不然反复失败的调用永远凑不满连续 2 次）；
        # 且清零保留 reminders 预算（审核 R-04：24h 最多 3 次按会话算，不按失败轮次算）。
        if st and st.get("sig") == normalize_input(tool, tin):
            st.update({"sig": None, "count": 0})
            save_state(sid, st)
            log_line("%s sid=%s tool=%s action=clear" % (time.strftime("%F %T"), sid, tool))
        elif st:
            log_line("%s sid=%s tool=%s action=keep" % (time.strftime("%F %T"), sid, tool))
        return
    sig = normalize_input(tool, tin)
    if st.get("sig") == sig:
        count = int(st.get("count") or 0) + 1
    else:
        count = 1
    st.update({"sig": sig, "count": count, "tool": tool, "last_fail": now})
    if count < TRIGGER_N:
        save_state(sid, st)
        log_line("%s sid=%s tool=%s action=count n=%d" % (time.strftime("%F %T"), sid, tool, count))
        return
    # 到触发线：先看预算（24h 内 ≤3 次、隔 ≥10 分钟），超了就只记数不提醒
    reminders = [r for r in st.get("reminders", []) if isinstance(r, (int, float)) and now - r < 86400]
    if len(reminders) >= MAX_REMIND_24H or (reminders and now - max(reminders) < COOLDOWN_SEC):
        save_state(sid, st)
        log_line("%s sid=%s tool=%s action=muted n=%d reminders24h=%d" % (time.strftime("%F %T"), sid, tool, count, len(reminders)))
        return
    reminders.append(now)
    st["reminders"] = reminders
    save_state(sid, st)
    log_line("%s sid=%s tool=%s action=remind n=%d" % (time.strftime("%F %T"), sid, tool, count))
    sys.stdout.write(json.dumps({"additionalContext": build_remark(tool, count)}, ensure_ascii=False))


if __name__ == "__main__":
    try:
        main()
    except Exception:
        pass
    sys.exit(0)
