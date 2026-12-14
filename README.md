# zcode-relay

**Relay & handoff automation for long-running AI coding-agent sessions.**
When one agent conversation runs long, three things break: cost grows super-linearly with the context, handoffs lose or silently rewrite instructions, and a fresh session loses permissions and working state. zcode-relay is a hook layer plus a single-file, stdlib-only Python engine that turns the handoff itself into a mechanical, verifiable artifact.

中文：长任务 AI 编程代理会话的接力与交接自动化。会话一长就坏三样东西——花费随上下文超线性涨、交接丢指令或带错、新会话丢权限丢状态。zcode-relay 用一层钩子加一个单文件纯标准库 Python 引擎，把「交接」本身变成机械可验证的产物。

## What it does / 它做什么

| # | Mechanism | What it solves |
|---|-----------|----------------|
| 1 | **Cost-based relay decision（三方比账）** — every trigger compares *continue* vs *hard relay* vs *soft relay* using the host's usage telemetry (median of the last 10 input deltas, winsorized); relay only when the median case saves ≥15% and the conservative case doesn't lose | Relaying on a whim burns quota; never relaying melts the context window |
| 2 | **Handoff card with verbatim quotes** — user instructions are extracted verbatim from the usage DB into card §0; `verify` re-proves them mechanically (count, wording, section completeness, citation ids) | "The new leg misread the task" becomes a FAIL, not a vibe |
| 3 | **Immutable checkpoints** — read-only, hash-chained JSON per leg; a consumed token refuses re-ingestion; corruption is restored, not edited | Cards overwritten or drifted between generations |
| 4 | **Soft relay（同对话软接力）** — compact in place instead of opening a new conversation: incremental state-file update → forgetting-budget self-check → two-phase-commit `soft` → continue in the same conversation; generation chain keeps full state text for rollback | Every new conversation pays a ~11-request re-orientation cost |
| 5 | **Permission inheritance** — one "full access" click in any leg upgrades the whole series (sticky, never downgrades); destructive commands always re-ask through a shared danger list | New sessions re-asking for approval forever |
| 6 | **Auto project & session bootstrap** — relay picks or creates the host project, renames sessions, adopts tokens; a pending leg is picked up by whichever session reads the registry first | Handoffs used to need a human at the keyboard |
| 7 | **Physical ceiling guard** — per-model input ceilings (local models with serial prefill freeze well before their nominal window) force relay before the wall | Local sessions stalling at 300K+ tokens |
| 8 | **Mailbox rulings & stuck-watch** — async verdicts between old and new legs without blocking the sender; stuck loops escalate to a cloud helper model | Verdicts lost while the receiver is mid-thought |

The engine exposes 19 subcommands (`relay`, `soft`, `verify`, `adopt`, `build`, `hook`, `rule`, `inbox`, `checkin`, `allow`, `inherit`, `danger`, `cost`, `status`, `leg-info`, `close`, `gen`, `lastmsg`, `restore`); the hooks call them, the model never invents names, numbers, or tokens.

## How it fits / 怎么接进去

The engine is one stdlib-only Python file (`hooks/handoff_card.py`) driven by the host agent's hook protocol — on ZCode: `UserPromptSubmit`, `PostToolUse`, `PreToolUse`, `PermissionRequest` — plus a launchd sentinel for unattended sessions. State lives in three places: a JSON series registry, immutable checkpoint JSONs, and per-task state files.

```
hook event ──> session_limit_check.sh ──> cost 3-way compare ──> inject reminder
                     │
                     v
              handoff_card.py   relay / soft / verify / adopt / build / rule / inbox / …
                     │
                     v
        series.json        checkpoints/cp-*.json   (hash chain, read-only)
```

## Repo layout / 目录

```
hooks/                  the relay engine and its hooks
  handoff_card.py       the whole engine: relay, soft, verify, cost, permissions, registry
  handoff_hook.sh       UserPromptSubmit/PostToolUse: relay-order detection, duplicate-leg stop, mailbox delivery
  handoff_perm.sh       PreToolUse: permission inheritance + destructive-command guard
  session_limit_check.sh  the sentinel: cost compare, relay reminders, ceiling enforcement
  session_limit_watch.sh  launchd sentinel for unattended sessions
  local_model_ceilings.txt  per-model physical relay ceilings
  companions/           adjacent pieces of the same system (stuck-watch, desktop-pet permission
                        hook, rule-routing/QA gate, quota sentinels, rules hot-reload notice)
docs/
  RELAY-RULES.md        the rule text (verbatim extract of the global AGENTS.md §6)
  SOFT-RELAY.md         soft-relay module: formulas, the 4-step compression pass, rollback
  CHANGELOG.md          every release: what changed, what it replaced, why
  EVIDENCE.md           the measured numbers behind the rules
  design-notes/         30 per-version design, review and measurement notes
  HANDOFF-FIRST-MESSAGE.md  the relay-order template injected into a new leg
examples/
  series.example.json   trimmed real registry (shape + one closed series)
  handoff-card.example.md  a real handoff card
  state-file.example.md    a real per-leg state file
  checkpoint.example.json  a real immutable checkpoint
  checkpoint-soft.example.json  a real soft-generation checkpoint (full state text + generation chain)
```

## Requirements / 依赖

- A ZCode-compatible agent host (the hook events above); a Claude-Code-style hook system can be adapted with little effort.
- Python 3, standard library only (`sqlite3`, `hashlib`, `json`, …). No third-party packages.
- macOS `launchd` for the unattended sentinel (optional).

## Install / 安装

1. Copy `hooks/` into `~/.zcode/hooks/`.
2. Register the hooks: `UserPromptSubmit`/`PostToolUse` → `handoff_hook.sh` and `session_limit_check.sh`; `PreToolUse` → `handoff_perm.sh`; `PermissionRequest` → your own hook that asks `handoff_card.py danger` (the bundled `companions/jarvis_perm.py` is one such implementation).
3. Optionally run `session_limit_watch.sh` from launchd every 10 minutes.
4. Keep `docs/RELAY-RULES.md` in the agent's always-loaded rules so the model knows the protocol it is playing under.

## Field status / 实战状态

Running daily on the author's two machines since 2026-11. As of 2026-12-14 the registry holds **52 series, 339 legs, 324 sessions**. Engine version v2.6.1 (2026-12-13); roughly twenty releases in three weeks, each documented with a design note and measured evidence (`docs/design-notes/`, `docs/CHANGELOG.md`, `docs/EVIDENCE.md`).

Adoption is brand new — and the qualification evidence here is deliberately not stars or downloads: it is the production record (two machines, every workday since 2026-11) and the per-release design notes with measured evidence listed above.

## Design principles / 设计原则

1. **Scripts name things; the model only writes state.** Series names, leg numbers, tokens and session parameters all come from the script — the model cannot drift them.
2. **User words are evidence.** Quotes are stored verbatim and re-verified; citation ids are position pointers, quotes are the anchors, so drift re-anchors instead of corrupting.
3. **Checkpoints are immutable.** A consumed handoff token refuses re-ingestion; a corrupted card is restored from the checkpoint, never edited in place.
4. **Decide by ledger, not by feel.** Continue / relay / soft is a cost computation with published thresholds and a decision log (`cost_decisions.log`) to audit the assumptions against.
5. **Rules only shrink.** Every new rule states which rule it replaces or merges.

## Language note / 语言说明

Working docs and code comments are Chinese-first (the author's working language); this README is bilingual.

## License

MIT — see [LICENSE](LICENSE).
