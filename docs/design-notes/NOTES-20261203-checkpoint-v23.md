# 2026-12-03 handoff_card.py v2.3：不可变检查点＋恢复验收（规则体检·第 2 棒，ScienceClaw 方案 R8）

- **线上文件**：`~/.zcode/hooks/handoff_card.py` 从 v2.2（md5 c2240293365e6c9887cb8e696533dfe4）打到 v2.3，md5 `482dd31decfdba019a15ac5ba6f58450`，131,548 字节，2026-12-03 09:05:31 上线；备份 `handoff_card.py.bak-20261203-090531`。
- **改了什么**：
  1. relay 在卡片校验通过后出一个不可变检查点 `~/.zcode/handoff/checkpoints/<系列ID>/cp-<棒次3位>-<handoff_id>.json`（独占创建 O_EXCL，落盘即 0400）。字段照 R8 的 c：schema_version、series_id、checkpoint_seq、handoff_id、created_at、creator_session_id、previous_checkpoint_hash、user_request_refs、goal、non_goals、hard_constraints、acceptance_tests、completed、open_obligations、next_action、decisions_and_rationale、failed_attempts、evidence_refs、environment_and_versions、permission_state、known_risks、card_hash；另存卡片全文、附录全文、首消息全文（给 restore 用）。handoff_id＝sha256(系列ID|棒次|令牌) 前 16 位。card_hash＝去掉它本身的规范化 JSON 的 sha256。
  2. 登记簿：系列加 `active_checkpoint`、`checkpoint_log`（与棒次的登记在同一把锁里写）；棒加 `handoff_id`、`checkpoint`；bind 时写 `consumed`（哪个会话、何时消费）。
  3. verify 加恢复验收：哈希链（序号连续、previous_checkpoint_hash 等于前一个的 card_hash、active_checkpoint 指链尾）、工作区卡片第 0～7 节与检查点存的一致、附录和首消息的哈希、第 2 节的产物（文件比 sha256，超过 256MB 只比大小，目录比存在）、第 1、3、4、5 节的引用比存在、权限取登记簿里系列的 mode、状态文件第 6 节的验收测试逐条跑。问题行带【风险信号种类】。
  4. adopt、build 对已消费的 handoff_id 拒绝重复建棒，并点名是哪个会话消费的；消费方自己重复 adopt 不算错。新子命令 restore：从检查点恢复卡片、附录、首消息，幂等，原有文件挪进 `.handoff-archive/`，不删。
  5. 状态文件可选第 6 节「验收测试」（每条一个命令）、第 7 节「踩过的坑和失败的尝试」、第 8 节「已知风险」：不进卡片，只进检查点。验收测试里的破坏性命令不代跑、算失败（Eric 2026-11-30：破坏性的要问他）。
  6. 上线前交接的系列（棒上没有检查点）照旧按卡片校验；下一次 relay 出链起点的检查点（序号＝下一棒的棒次，没有前驱）。
- **怎么打的**：`patch_v23.py`（本目录），`python3 patch_v23.py <基线> <输出>`，14 处锚点恰好出现一次才写盘；基线是线上 v2.2，从更早的基线重打时排在最后。
- **测试**（在 `/tmp/cp-new`、`/tmp/cp-base` 两个拷贝目录里跑，登记簿、放行名单、检查点目录都在沙箱，两个数据库只读）：
  - `test_cp.py`（本目录）55 项断言全过，输出 `test.leg20-cp.out`。
  - `test_v21.py` 163 项全过（`test.leg20-v21.out`）；未打补丁的基线也是 163 项全过（`test.leg20-base.out`）。任务书写的「165 项」与实测不符，实测基线是 163。
- **测试抓到、已修掉的**：① 产物哈希校验读了错的键名，内容变了没拦住；② 卡片被删、被别的系列的卡覆盖、没有标记时 verify 直接退出，不给恢复命令；③ 消费方自己重复 adopt 被当成重复建棒；④ 同一根棒重新 relay 时，接替的检查点把被作废的那个当前驱，链条断。
- **对着 11 类事故**（rules-review/sc-chunk-3.txt 第八节）：4 卡片被覆盖、过期、串线 → test_cp 的 T5、T6、T7；5 重复建棒 → T8、T9（三个会话同时 adopt，恰好一个成功）；7 一读卡就校验失败 → T4，问题行带风险信号种类；8 钩子文件被别的线改掉 → 检查点记四个钩子文件的 md5（只报不拦）。其余几类不在这一步的范围：1、2、10 归 A（R9），6、9、11 已有各自的办法。
- **上线后的真实触发**：09:08:34 本会话的工具调用经过新脚本的 allow（`~/.zcode/handoff/perm.log` 有行），`hook-errors.log` 没有新行；对上线前交接的本系列卡片 verify 输出「按旧卡片校验」。本棒交棒是这个系列第一次真实出检查点，结果看下一棒开工时的 verify。
- **没测到的**：超过 256MB 的大文件只比大小那条；验收测试超时分支；带附录（长原话挪进附录）的恢复；hook 子命令的代码没改，只靠回归覆盖；旧系列「第一次出检查点」只用沙箱里手搭的登记簿测过（T14），线上还没遇到。
- **接力注意**：以后改 handoff_card.py 里卡片的文字（PROTOCOL、SECTION6、首消息），卡片会变，检查点里存的 card_text 跟着变，不影响链条（每个检查点存自己那一张）。
