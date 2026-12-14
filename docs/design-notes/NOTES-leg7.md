# 第 7 棒留下的现场（2026-11-28，会话 sess_87d55db0-75f1-4d29-bc24-6140de446674）

第 7 棒到线（25 个请求、单次输入 116K）时只把补丁代码写完了，测试没写、没上线。下面是接手要用的全部信息。

## 一、补丁链（第 7 棒核实过，能逐字节重现现有两份副本）

- 基线＝`~/.zcode/hooks/handoff_card.py.bak-20261127-161357`（v2，61767 字节，md5 96c752844cb0c12e026f7cb7d422f455）。备份直接放在 `~/.zcode/hooks/` 下，没有 `.backup` 子目录。
- 重打副本：`python3 patch_v21.py <基线> handoff_card.py` 和 `python3 patch_v21.py <基线> handoff_card.py.date --with-date-head`。
- 改前的两份副本 md5：不带日期头 c7b426eee1c7fd6e238f806a2c1e8e1f（＝线上），带日期头 56233ce2d12cfafb66ca28481875b160。
- 两个钩子 shell 脚本（session_limit_check.sh、handoff_hook.sh）这轮不用动，线上已是 patch_sentinel.py 打出来的版本。

## 二、patch_v21.py 里已经改了什么（main() 末尾「v2.1.1」一段，按 2.1～2.4 排）

- 2.1 放行名单：新函数 `leg_inherits(s, lg)`，`rewrite_allow` 和 `do_allow` 共用这一个判断。
  **和卡片第 3 节第 1 步的建议有一处不同**：已交棒的棒，下一棒是 pending 也放行（建议里只写了 active）。原因：relay 把下一棒登记成 pending，旧棒紧接着要做的改名、建会话、adopt 都发生在下一棒还是 pending 的那段时间；只认 active 修不到这段。
- 2.2 rule 打印：新函数 `last_command_id(con, sid)`；`do_rule` 开头用 `contextlib.suppress` 打开只读库，读不了就是 None；`RULE_PRINT` 整段重写。库已核对：`session_input.id` 形如 `queue_<commandId>`，新棒由 CreateSession 建出来的那条也在（第 7 棒自己的是 `queue_app-control-8e866888…`）。这条路第 7 棒没能验：会话用 WaitSessions 查自己会被拒（`Cannot wait for the calling root session`），只能由旧棒对新棒用，或在一次性测试会话上验。
- 2.3 暂停点：首消息第 3 条、卡片第 7 节①、checkin 打印②各加一句「这就是暂停点」。
- 2.4 比账：`RULING_REQUESTS = 3`，公式和打印都改用它。
- 2.0 头注加 v2.1.1 四行。锚的是「# 用法：」（v2.1 头注最后一行锚不上，原因没查）。

## 三、还没做的

### 1. 测试（test_v21.py）

T9 里 rule 的断言要改，旧的「① 查它是否正忙：ListSessions」已经不存在：

```python
    cmd = sqlite3.connect("file:" + HOME + "/.zcode/cli/db/db.sqlite?mode=ro", uri=True).execute(
        "SELECT id FROM session_input WHERE session_id=? AND status='promoted' AND id LIKE 'queue_%' ORDER BY rowid DESC LIMIT 1",
        (L3,)).fetchone()[0][6:]
    code, out = run(env, "rule", "--session", M1, "--id", "m1", "--verdict", "ok", "--text", "测试裁决")
    ok(code == 0 and '① WaitSessions（mode="any"，timeoutMs=0）' in out and f'"commandId":"{cmd}"' in out
       and "② 返回 status=running 且带 executionId → InterruptSession" in out and "它空闲时门铃直接开新回合，不用中断" in out
       and "先读完裁决再继续" in out and "已记入卡片第 8 节" in out and "query=" not in out, "rule 打印：库取命令、查忙闲、中断、后门铃", out)
```

新增放行名单一组（卡片第 3 节第 1 步的五条）。allow 子命令收 stdin 的 JSON；名单文件在沙箱的 `allow-sessions.txt`：

```python
def allow_call(env, sid, command="ls"):
    code, out = run(env, "allow", "--session", sid,
                    stdin=json.dumps({"session_id": sid, "tool_name": "Bash", "tool_input": {"command": command}}))
    try:
        return json.loads(out)["hookSpecificOutput"]["permissionDecision"]
    except Exception:
        return "无"


def allow_file(env):
    return set(open(env + "/allow-sessions.txt", encoding="utf8").read().split())
```

流程：新建沙箱，登记一个 yolo 系列（第 1 棒＝L1，写法同 t_keep_and_second_relay）→
- `relay --session L1` 后：名单含 L1（①），`allow_call(env, L1) == "allow"`（②）；
- `adopt --session M1 --token …` 后：名单＝{L1, M1}；
- `relay --session M1` 后：名单含 M1、不含 L1，`allow_call(env, L1) == "无"`（③）；
- `allow_call(env, M1, "rm -rf /tmp/x") == "ask"`（⑤）；
- 往登记簿里再加一个 mode=build 的系列（第 1 棒 handed_off、第 2 棒 active，会话 ID 用假的 sess_b…），用 `adopt --session L3` 触发一次写登记簿 → 名单里没有它们，`allow_call` 返回「无」（④）；
- `close` 掉 yolo 系列 → 名单为空。

再测 rule 查不到命令：登记一个 yolo 系列，第 1 棒＝M1（handed_off），第 2 棒＝假会话 `sess_00000000-0000-0000-0000-000000000000`（active）→ `checkin --session 假会话` → `rule --session M1 --id m1 --verdict ok` → 输出含「跳过中断，直接发门铃」、不含「① WaitSessions」。

暂停点和比账：checkin 打印、首消息文件、卡片第 7 节都含「这就是暂停点」；`cost` 输出含「监管裁决 3」，并且接力那个数＝按 3 个裁决请求重算的值（从用量库取 input_tokens 自己算一遍再比）。

### 2. 上线（卡片第 3 节第 4 步）多一条

`handoff_perm.sh` 的快路径先查会话在不在 `allow-sessions.txt`，不在就直接退出。名单只在写登记簿时重写，所以替换线上文件后要马上重写一次名单，否则旧棒要等到下一次写登记簿才生效。办法（不改登记簿）：

```
python3 -c "import sys; sys.path.insert(0, '$HOME/.zcode/hooks'); import handoff_card as h; h.rewrite_allow(h.load_reg())"
```

### 3. 其余照卡片第 3 节

记忆 relay-quota-audit 里「比账脚本把裁决少算 2 个请求」那句要同步改；AGENTS.md 5c③⑤⑥、README、汇报都还没动。

## 四、第 7 棒交第 8 棒时出的事（2026-11-28）

- 13:12:30 relay。第 7 棒的改名、建会话两个调用到 13:28 才执行（被压约 15 分钟；perm.log 里没有第 7 棒的任何记录）。
- 占位时限 10 分钟。13:27:45 别的会话补建了第 8 棒（sess_51bde8ad-1023-4e46-a565-16ada556c84d），13:27:51 登记。是谁补建的没查。
- 13:28:06 第 7 棒被压的 CreateSession 执行，建出重复会话 sess_8e7506e5-128b-42f9-960b-367d0b998c28：登记簿里没有它，标题和真棒一样，它照着卡片开工（13:29 时已有 10 条消息）。13:3x 第 7 棒中断了它、改名、归档，并通知了第 8 棒。
- hook 只在「有待接力的棒」时才按令牌登记，不会告诉带令牌到达的重复会话停手。
- 设计上还缺一道（待 Eric 或下一棒定）：带令牌到达的会话发现令牌已被别的会话承接 → hook 注入「你是重复会话，停手」。旧棒的建会话调用是 AI 直接发的，执行前没法再查一次登记簿，只能靠这道兜底。修放行名单能消掉「被压」这个起因，消不掉「占位过期＋补建」的竞态。
