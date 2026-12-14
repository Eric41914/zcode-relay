#!/usr/bin/env python3
# 交接卡片（2026-11-24 建；2026-11-26 v2＝接力自动化）。
# 目的：交接不丢指令、不带错、不产生分歧；接力的定名、定棒次、首消息、建会话参数全由脚本给，AI 只写"状态"。
# 做法：用户原话由脚本从数据库逐字抽取写进卡片；verify 用同一个数据库做机械证明：
#       原话一条不少、一个字没改、卡片不超体量、必填节填全、决策引用的编号存在。
# v2 新增：
#   - 系列登记簿 ~/.zcode/handoff/series.json：系列名只定一次、棒次由脚本数、链上每个会话都有登记；
#   - relay：一步生成卡片＋校验＋接力令，并打印「接力指令」（改名、建会话、登记都用脚本给的原文）；
#   - hook：任何会话按登记簿发现待接力的系列就自动承接（不再依赖"本工作区根目录有没有 HANDOFF.md"）；
#   - allow：接力棒继承系列的 yolo（Eric 2026-11-26 选定「继承＋拦危险命令」），破坏性命令改为询问用户；
#   - cost：接力前比账（AGENTS.md 审核用量细则 5a），两组数字全由脚本从用量库算。
# v2.1（2026-11-27）：到线接力自动定项目、补建、裁决先中断再送达
#   - relay 自动定项目：--project 指定 → 系列已记的 → 会话或卡片目录所在的 → 按系列名匹配 → 以系列名新建；
#     临时对话到线不再只登记待接力，一律在项目里建新棒；
#   - build：待接力的棒谁读到谁代建（同一根棒同一时间只有一个会话在占位建）；
#   - rule：裁决送达前先中断正忙的新棒，新棒读完裁决从中断处继续；
#   - 卡片第 8 节从系列信箱重建，上一棒的裁决记录不再丢。
# v2.1.1（2026-11-28）：交棒后的旧棒仍在放行名单；rule 打印按实测改；比账的裁决请求数按实测改
#   - allow：刚交棒、下一棒还在待接力或已开工的旧棒照旧放行（它还要改名、建会话、adopt、裁决）。之前 relay 一跑完就被移出，
#     交棒后的调用掉进审批，排队的门铃被压了 18 小时；更早交过棒的、首棒不是 yolo 的照旧不放行；
#   - rule：从用量库取新棒最近一条已送入输入的 commandId → WaitSessions(timeoutMs=0) → running 才 InterruptSession → 门铃；
#     不再用 ListSessions 判忙闲（运行中也显示 idle、没有 executionId）；
#   - cost：旧会话裁决按 3 个请求算（原按 1 个）。
# v2.1.2（2026-11-28）：VERIFY FAIL 修复——用户 @插件 时系统附带的 <plugin_reference> 块不再算用户原话；
#   chain_messages 只跨棒去重、同一棒内文字相同的两条原话都保留（原来棒内也去重，卡片少一条、校验的回退路径不少，必 FAIL）
# v2.2（2026-11-30，第 17、18 棒）：权限继承——Eric 在任一棒点过「完全访问」，整个系列（首棒也算、以后的棒、子代理）都放行，平台把模式退回了也不退；点过的事实取自用量库事件行＋user-yolo.txt。新棒发完报到和门铃就停，等裁决到了再继续。破坏性命令要问 Eric（Eric 2026-11-30：「破坏型命令，就是破坏型的指令，还有行为都是要问我一下的，其他的无所谓。」）：钩子回 ask，不在放行范围里的会话也问；清单只此一份，桌宠钩子 jarvis_perm.py 用 danger 子命令共用
# v2.1.5（2026-11-30）：系列权限跟着本棒的实际模式升、只升不降；实际模式改读 session_entry 的 runtime/execution_state（session.permission 是建会话时的值，手动切换后不变）
# v2.1.4（2026-11-29）：比账算上换对话的隐性成本——新棒重新理解任务（开工核对、读卡片）、旧会话重新裁决、晚到的门铃；接力要比继续省一成以上才判接力（Eric 2026-11-29：新对话重新读、重新裁、重新做之后仍比继续做省，才换对话）
# v2.1.3（2026-11-28）：带已被承接令牌到达的重复会话由钩子叫停（Eric 定）；裁决送达：新棒有排队中的输入就不中断
#     （原称 v2.1.2；上面两行的 VERIFY FAIL 修复是别的系列 2026-11-28 15:46:59 先上线的，本补丁从基线重打时一并打上，所以改称 v2.1.3）
#   - rule：先查用量库里新棒此刻有没有排队中的输入（session_input：delivery='queue'、status='admitted'）→ 有就不中断、只发门铃
#     （中断前已排队的输入中断后不自己开跑，带着它的会话新发的输入一律被拒收，2026-11-28 实测）；没有 → 先中断正忙的新棒、
#     再发门铃，顺序不能反；门铃返回 queued 就不再中断；被拒收（heldQueueDispositionRequired）如实告诉用户；
#   - hook：身份阶段先看首条用户消息里的接力令（只认这一处）；令牌对应的棒已被别的会话承接 → 注入「立即停手」，这一次不附带代建提醒；
#     会话在库里还没有消息时不写标记，下一次钩子事件再查（新会话头一次钩子调用常早于消息写库，之前身份文字因此从没注入过）；
#   - bind：承接后令牌留在 bound_token（token 照旧清空）；上线前承接的棒查用量库 session_input；
#   - handoff_hook.sh：标记不在就调 hook（原来还要求登记簿里有待接力的棒或本会话，重复会话到达时两条都不满足）。
# v2.6.1（2026-12-13，Tassomai满分·第 2 棒）：verify 的【权限无法证明】接受平台模式「guarded」。
#   根因：平台有 build／guarded／yolo 三种权限模式（session.permission 与 runtime/execution_state 实测），
#   首棒会话是 guarded 时 relay 把 guarded 抄进系列登记簿，而 verify 只认 yolo／build，第 2 棒一开工就 FAIL。
#   guarded 是登记在册的真实平台模式（全库 14 个会话），证明得了新棒的权限，加进白名单；yolo 只升不降的第二条判定不变。
# v2.6（2026-12-11，同对话软接力；Eric 2026-12-10 提案＋2026-12-11「可以，就这么做」）：到线判定从两方比账改三方
#   min(继续原上下文, 同会话软接力, 新对话硬接力)——软接力＝判了接力也不开新对话，在自然边界做一次压缩 pass：
#   状态文件字段级增量更新 → `soft` 子命令校验提交（两阶段提交：预检不过不落检查点、旧上下文不裁）→ 同对话继续。
#   新增判定 soft、常量 SOFT_COMPRESS_REQUESTS；cost 机器行加 SS25/SS50；soft 检查点＝世代链（cp-soft-<gen>-<sid8>.json，
#   含状态全文可回滚）。压缩后单次输入按首请求水平估（s0=ins[0]，系统规则＋状态文档＋最近窗口），与硬接力 traj 同口径；
#   「平台真裁旧历史」这条假设一周后用 cost_decisions.log 核。
# v2.5.6（2026-12-10，本地模型稳定性·第 13 棒）：已登记契约修订的来源编号随链漂移的自愈。
#   根因（本日第 13 棒开工时实际发生，VERIFY FAIL）：链里插进新原话（老会话的迟到消息「什么收工」、漏网当原话的系统日期提醒）后
#   第 0 节编号整体推移，检查点（不可变）里 E56 记的 #66 指到了别的原话——verify 永远报【无来源修改】、relay 对同一事件报
#   「已经记过、内容还不一样」拒登（下一棒交不出去）；卡片第 7 节的恢复提示「旧会话重新运行 relay」做不到（棒已交，再 relay 会凭空多一根棒）。
#   修法：引文是来源凭据，编号只是位置指针——引文在当前链里找得到就按引文重新定位：relay 刷新已登记事件的 refs 并打印一行（进快照），
#   verify 报「引文位置漂移」注记不算 FAIL；引文一条都对不上（真损坏）relay／verify 照旧拦（v2.5.2 的 leniency 收紧：引文没了不再放行）。
#   另：is_system 增拦「The date has changed」日期提醒（它进链是本次漂移的推手之一）。
# v2.5.5（2026-12-09，本地模型稳定性·第 8 棒）：relay 当场拦状态文件第 6 节的「文档行」——验收测试行必须是裸命令。
#   同根因第二次（第 4 棒 state04.md、第 7 棒 state07.md 都写成「`命令` → 说明」的文档行）：verify 把整行喂给 bash，
#   反引号成了命令替换、说明文字成了命令名，退出码恒 127，新棒一开工就 VERIFY FAIL；检查点不可变，旧棒的坏行进去了只能下一棒自愈。
#   带反引号、带「→」、或冒号前是带汉字的散文前缀（前缀里无引号）的行，relay 当场报错不让它进检查点；写法同 v2.5.2 的占位符门禁。
# v2.5.4（2026-12-05，规则体检·第 10 棒；Eric 2026-12-05 在第 9 棒末尾的原话：「增量取中位数并截尾……保护期内记录比账／两个来源的 token 数取较大者／
#   后悔值／取消的线留作统计字段这些都做了，按原样做会适得其反，所以改了参数的按照你改的来做，现在就开始」；方案同 rules-review/sc-answer-limit-20261205.md）：
#   - 每请求增量改成「最近 10 个增量、负的按 0、超过 GROWTH_CAP=9000 的截到 9000、取中位数」（原：首尾差÷个数）；继续成本、新会话轨迹、硬线接近都用它；
#   - 单次输入取库里的列值和 API 回包记录（raw_usage_json.inputTokens）的较大者；最近一个请求没有输入记录（被取消、出错）＝数据缺失：
#     不做经济判定（新增判定 nodata），forced／hard 照常判；
#   - 每次比账往 ~/.zcode/hooks/.state/cost_decisions.log 追加一行（后悔值统计的原料；统计脚本 rules-review/cost_stats_20261205.py）；
#   - 机器首行末尾加只记录、不参与判定的字段：CAP（被截尾的增量个数）SRC（输入的来源）OLD25／OLD40／OLD10／OLD15（取消掉的旧线）；
#   - 自动判定的参数（15%／10%／14／3／60 万、剩余寿命表、收尾 3、开工 11）照 Eric 的意思不动。
#   - 第 12 棒独立终审后修两处（patch_v254b.py）：API 回包里 inputTokens 是布尔值的不算输入；旧线四项按全部请求数记（含没有输入记录的）。
# v2.5.3（2026-12-05，规则体检·第 9 棒）：比账从固定「剩余 20 个请求」改为按未来成本＋历史剩余寿命表自动判定——
#   Eric 原话：「很多时候……它可能它刚调用一点，然后刚任务 理解完毕之后就到软线了」
#   「根据他给出的方案，你再调整一下接力的这个，就是什么时候接力这个限制」。
#   ScienceClaw 方案：rules-review/sc-answer-limit-20261205.md（草稿层，数字我方复算过）。
#   - OPEN_REQUESTS 8→11（2026-11-29 实测中位 11）；新增 STARTUP_REQUESTS=14 启动保护期、OBSERVE_MARGIN=0.10 观察档、
#     RELAY_MARGIN_AUTO=0.15 自动接力档（ScienceClaw 原建议保守情形也省 15%，按本机剩余寿命表算要到单次输入 28 万才触发、
#     等于几乎不接力，AI 调整为「中位省 15% 且保守不亏」）、HARD_INPUT=600000 硬上限、HARD_HORIZON=3、
#     COST_R_TABLE 本机近 7 天剩余寿命表（脚本 rules-review/limit_table_20261205.txt）；
#   - cost 第一行改为机器可读（VERDICT=…），自动判定六种：forced／hard／relay／observe／continue／startup；
#     显式 --remaining 照旧只算一个剩余数；DEFAULT_REMAINING 没人引用，删除。
# v2.5.2（2026-12-05，规则体检·第 9 棒；Eric 2026-12-05 在第 8 棒定的两件事，加一处门禁）：
#   - 建基线时按原话子串自动认领条目来源（Eric：「建契约基线时要不要按原子子串自动认领条目来源？」→「要」）：条目正文和每条原话都只留汉字，
#     最长公共子串不少于 MIN_QUOTE 个汉字就把那条原话记进这条的 refs（日期、版本号、英文名碰巧相同不算：那些不是汉字）；正文里写了「依据 #n」的照旧；
#     只在没有契约的系列第一次建基线时做，已有契约的基线一个字节不动；转述的认不出来，碰巧字相同的（套话、汉字写的日期）会被认成——都是已知局限，后者在开工对照里标「（按字面认领）」；
#     不改条目文字，不改卡片第 1、4、5 节的渲染；
#   - 改语义的修订（ADD、AMEND、REVOKE、BASELINE_DEFECT）必须写「依据：#n」（Eric：「强制写依据的原话编号」），引文必须出自所列的原话；
#     没写当场报错、不登记；之前已经记下、原样带着的事件不受影响；
#   - verify 的开工对照和 relay 的输出里每条契约后面印「｜依据 #n」（正文里已写依据编号的不重复印）；
#   - 状态文件第 6 节（验收测试）里带没填的占位符（<拷贝目录>、<测过的副本>）relay 当场报错：这种行 verify 没法代跑，新棒一开工就 VERIFY FAIL
#     （规则体检·第 9 棒开工时实际发生）；verify 碰到带占位符的命令，问题行里明说是占位符没填、按真实参数自己跑。
# v2.5.1（2026-12-05，规则体检·第 7 棒；独立终审 REVIEW-20261205-v25-part2.md 的 P1～P5、P7）：#   - 照抄比对改全等（去空白后），比的是卡片照契约渲染出来的行：条目后面多写的尾巴原来按「开头相同」放行、悄悄丢，现在报错；
#     照抄带「已撤销」那一行、带争议或已决尾注的卡片必过；修订前的旧样子和修订后的样子都算照抄；
#   - 条目的状态转换不留死路：已决的可以 REVOKE、AMEND，撤销的可以 AMEND 恢复成现行条目（原来记的撤销、结论、证据、缺陷一并清掉），
#     报错提示改成走得通的路；
#   - 建基线跳过占位行「（无）」「（待填…）」，跳过了在说明里写明；
#   - 修订事件的标题不在第 9 节里（标题认不出、写进别的节、追加到别的节后面）当场报错，不再静默不生效；第 9 节标题以「契约修订」开头也认；
#   - RESOLVE 的证据文件 verify 时比 sha256：内容变了在概览里报，不拦（证据常是往后还会写的文档，和产物、引用「内容已变不计」同口径）。
# v2.5（2026-12-05，规则体检·第 5 棒；ScienceClaw 方案 H2＋触发式回锚；Eric 2026-12-05：「不是要把接力，就是删去，而是把接力的那个漂移度拉到最低」）：#   - 契约层：卡片第 1、4、5 节（G 目标、N 不做什么、Q 未决／T 口径、C 硬约束／D 决策）由脚本从「契约基线＋修订事件」生成，逐棒逐字沿用；
#     基线在本系列第一次 relay 时从状态文件的第 1、4、5 节建起（在跑的旧系列也是这样），之后不可变；
#   - 修订只追加：状态文件第 9 节「契约修订」里的事件（ADD、AMEND、REVOKE、RESOLVE、BASELINE_DEFECT、NOCHANGE、ANCHOR），改语义的必须带 Eric 原话的
#     精确子串（去空白后核对）；引不上＝无来源修改，不生效，relay 当场不登记并说明改法；条目不删，失效的 REVOKE、和原话冲突的记 BASELINE_DEFECT；
#   - 有契约后状态文件只写第 2、3 节（进度），第 1、4、5 节至多照抄；写了契约里没有的行直接报错，不许悄悄丢；
#   - 回锚：每 3 棒强制一次（契约和原话冲突、契约接近预算时提前），那一棒 relay 时第 9 节要有 ANCHOR、原话要全部被契约覆盖，否则不登记；
#     其余时候没覆盖的原话只提醒；verify 通过后打印「开工对照」、原话覆盖和回锚提醒；
#   - 检查点带契约快照：恢复验收核对基线没被改、修订只追加、引文还在数据库原话里、卡片几节就是契约渲染的样子。
# v2.4（2026-12-03，规则体检·第 3 棒；ScienceClaw 方案 R9；Eric 2026-12-03：「取消默认的旧棒监管，改成只在风险信号出现时才升级改」）：
#   - 默认不唤醒旧棒：新棒 verify 看到 VERIFY OK 就直接按卡片接着做，不发监管请求、不停下等裁决（首消息第 3 条、卡片第 6、7 节、adopt 都这么写）；
#   - 风险信号才升级：VERIFY FAIL 的每一项都算——带【】的七种恢复验收信号，和原话条数或哈希不符、缺节、决策引用不存在、超体量、卡片被覆盖时的直接报错
#     （先按提示 restore，修不好再升级）；另外三种不用等 verify：缺 Eric 的原始要求、要改已定的决策、即将做破坏性或不可逆的操作；
#   - 升级做法沿用信箱：新棒停手 → checkin（文字改称升级请求）→ 门铃 → 向用户报一行；往返上限 2 次；旧棒不响应走 lastmsg 降级；
#   - cost：旧棒裁决、晚到的门铃按 0 个请求算（默认不再发生；风险升级偶发，一周后用 rules_metrics 数实际次数再校准）。
# v2.3（2026-12-03，规则体检·第 2 棒；ScienceClaw 方案 R8）：每次接力出一个不可变检查点（~/.zcode/handoff/checkpoints/<系列ID>/cp-棒次-handoff_id.json，
#   独占创建、落盘即只读），登记簿的 active_checkpoint 指向它、checkpoint_log 记链；新棒开工先过恢复验收（verify：哈希、序号和哈希链、
#   卡片与检查点一致、已完成的产物、引用的文件、验收测试、权限取自系列登记簿）；同一个 handoff_id 只能被消费一次（bind 记 consumed，
#   adopt / build 对已消费的拒绝重复建棒）；restore 从检查点恢复卡片、附录、首消息。状态文件可选第 6 节「验收测试」（每条一个命令，
#   破坏性的不代跑）、第 7 节「踩过的坑和失败的尝试」、第 8 节「已知风险」：不进卡片，只进检查点。上线前交接的系列照旧按卡片校验，
#   下一次 relay 才出第一个检查点（链起点，没有前驱）。
# 用法：
#   python3 handoff_card.py relay  --session SID --workspace 目录 --state 状态文件.md [--series-name 短名] [--project 项目ID]
#   python3 handoff_card.py adopt  --session 新棒SID (--token 令牌 | --series 系列ID或系列名)
#   python3 handoff_card.py build  --session 本会话SID [--token 令牌] [--release]   （给待接力的棒代建会话）
#   python3 handoff_card.py hook   --session SID [--marker 文件]      （钩子用；stdin 收钩子给的 JSON）
#   python3 handoff_card.py allow  --session SID                      （钩子用；stdin 收 PreToolUse 的 JSON）
#   python3 handoff_card.py danger                                   （钩子用；stdin 收命令正文，是破坏性命令就打印 dangerous）
#   python3 handoff_card.py cost   --session SID [--remaining 剩余请求数]
#   python3 handoff_card.py soft   --session SID --state 状态文件.md   （v2.6：软接力压缩校验与提交——两阶段提交＋世代检查点＋遗忘预算清单）
#   python3 handoff_card.py status
#   python3 handoff_card.py close  --series 系列ID或系列名
#   python3 handoff_card.py gen    --session SID [--workspace 目录] [--title 标题] [--state 状态文件.md]   （旧用法，保留）
#   python3 handoff_card.py verify [--session SID] [--workspace 目录]
#   python3 handoff_card.py restore --token 令牌或handoff_id [--workspace 目录]   （v2.3：从不可变检查点恢复卡片、附录、首消息）
#   python3 handoff_card.py lastmsg --session SID [--chars 字数]
# 约定：
#   - 体量估算：汉字和全角字符按 1 个 token，其余每 4 个非空白字符按 1 个（偏保守）。整张卡片上限 10000（2026-12-05 起，原 8000）。
#   - 原话合计超过预算时，把最长的几条挪进同目录 HANDOFF.appendix.md，卡片里留索引和开头。
#   - 同一会话重复生成：保留已填的状态，只刷新原话（交接途中用户又发了消息时用）。
#   - 工作区里若有别的会话留下的 HANDOFF.md，先挪进 .handoff-archive/ 再生成，不覆盖。
#   - 数据库只读打开。人用的子命令出错一律打印原因并以非 0 状态退出，不静默；钩子用的子命令出错不出声。
import argparse
import contextlib
import datetime
import difflib
import hashlib
import json
import os
import platform
import re
import secrets
import select
import sqlite3
import subprocess
import sys
import time
import uuid

DB = os.path.expanduser("~/.zcode/cli/db/db.sqlite")
HANDOFF_DIR = os.path.expanduser("~/.zcode/handoff")
REGISTRY = os.environ.get("HANDOFF_REGISTRY") or os.path.join(HANDOFF_DIR, "series.json")
ALLOW_FILE = os.environ.get("HANDOFF_ALLOW") or os.path.join(HANDOFF_DIR, "allow-sessions.txt")
GRANT_FILE = os.environ.get("HANDOFF_GRANT") or os.path.join(HANDOFF_DIR, "user-yolo.txt")   # v2.2：Eric 点过「完全访问」的会话
CARD_TOKENS = 16000   # 2026-12-12「模型调配方案」第 13 棒：14000 改 16000（原话到 99 条，第 2、3 节压到只剩指针仍超 848；备份 .bak-cardtokens-*；记在 AGENTS.d/CHANGELOG.md）｜2026-12-06 第 22 棒：12000 改 14000（原话累积到 118 条，第 2、3 节压到只剩一行仍超 41）；上一版 12000 是同日第 20 棒改的，见 .bak-leg22-*
VERBATIM_BUDGET = int(os.environ.get("HANDOFF_VERBATIM_BUDGET", "1800"))
HEAD_CHARS = 160
WRAP_REQUESTS = 3            # 到线后收尾要跑的请求数：写状态并生成卡片、建会话并登记、收尾
RULING_REQUESTS = 0          # 旧会话裁决一次要跑的请求数。v2.4（2026-12-03，Eric 裁定取消默认的旧棒监管）起默认不裁决，按 0 算；风险升级偶发，一周后用 rules_metrics 数实际次数再校准。
#                               原按 5 算（2026-11-29 实测本系列 10 次接力「新棒报到→裁决送出」中位 4.5 个）
OPEN_REQUESTS = 11           # 新棒开工到能干活要跑的请求数（重新理解任务：读卡片和笔记、开工核对）。v2.5.3 改按 11 算：2026-11-29 实测本系列 10 次接力「开工→报到」的中位就是 11 个（原按 8 算）；估高只会偏向「继续」
LATE_DOORBELL_REQUESTS = 0   # 新棒正忙时裁决已由钩子送到，门铃仍在它回合结束后到达一次，多花 1 个请求（2026-11-28 第 15 棒实测）。v2.4 起默认不裁决、没有这一趟，按 0 算
RELAY_MARGIN = 0.10          # 显式给了 --remaining 时用的门槛：接力要比继续省下这么多才算更省（继续随时可以再换，换了退不回去；AI 定的参数；Eric 2026-11-29 的原话是算上隐性成本仍更省才换）
STARTUP_REQUESTS = 14        # 启动保护期：前 14 个请求不做经济提醒（v2.5.3；11 个开工请求＋3 个缓冲，AI 定的设计参数）
OBSERVE_MARGIN = 0.10        # 中位情形（p50）省这么多＝observe 经济性提示（v2.5.3）
RELAY_MARGIN_AUTO = 0.15     # 中位情形省这么多、并且保守情形（p25）不亏＝relay。v2.5.3：ScienceClaw 原建议「保守情形也省 15%」，按本机剩余寿命表算要到单次输入 28 万才触发、等于几乎不接力，AI 改成这个两条件版
SOFT_COMPRESS_REQUESTS = 2   # 软接力一次压缩 pass 的请求数（v2.6）：写状态文件增量＋soft 校验提交，AI 定的；一周后用 cost_decisions.log 校准。
                             # 压缩后请求的单次输入按 s0＝本会话首请求水平估（系统规则＋状态文档＋最近窗口），和硬接力的 traj 同口径；
                             # 这条假设依赖平台真裁旧历史（ZCode 自动摘要），未实测前 soft 判定算「待验证」
SOFT_DIR = os.path.join(HANDOFF_DIR, "soft")   # 软接力世代检查点目录（v2.6）：cp-soft-<gen 三位>-<sid8>.json，独占创建、落盘即只读
FORGET_BUDGET = [            # 遗忘预算清单（v2.6，吸纳 ScienceClaw 方案）：提交前逐条自答，答案写进回复；
                             # 产物路径存在性和状态体量有脚本机械核（do_soft 里），其余靠模型逐条回答
    "这次压缩删掉了哪些字段？（约束、验收项、未决问题的条数不该无声变少）",
    "哪些约束失去了来源？（authority=user 的条目只能由用户消息或明确授权改）",
    "哪些完成项没有证据？（第 2 节要指到文件路径或测试结果，不能光说做完了）",
    "哪些未决问题消失了？（不许压缩器替用户自行补答案）",
    "计划有没有被写成完成？（「要改 X」≠「已改 X」；「可能由 Y 导致」≠「原因是 Y」）",
    "哪些旧标识符（路径、符号名、决策编号）在新状态里完全不可达了？",
    "状态体量有没有异常缩水？（脚本核：新一代状态不到上一代一半就出注记）",
]
HARD_INPUT = 600000          # 单次输入安全上限（token）：到了一律 forced（v2.5.3；AGENTS.md 审核用量细则第 5 条的技术保险）
HARD_HORIZON = 3             # 再加这么多个请求就到 HARD_INPUT＝硬线接近（hard，v2.5.3）
GROWTH_CAP = 9000            # 每请求增量的截尾线（v2.5.4）：最近 10 个增量里超过它的截到它。数出自 ScienceClaw 那条的「本机 p90」；
                             # 2026-12-05 复算（scratch/v21/probe_v254.py，近 7 天）：每个会话平均增量的 p90＝8.6K、逐个相邻增量的 p90＝10.8K、
                             # 各评估点最近 10 个增量的 p90＝8.3K，9K 落在里面，照它用
COST_LOG = os.path.expanduser("~/.zcode/hooks/.state/cost_decisions.log")   # 每次比账追加一行（v2.5.4；后悔值统计的原料，和哨兵的 cost_inject.log 同目录）
COST_R_TABLE = [             # 历史剩余寿命表（v2.5.3）：本机近 7 天实测，单次输入第一次到这一档之后还跑了多少个请求（≥10 个请求的会话，p25／p50；
                             # 造表脚本 workspace/rules-review/limit_table_20261205.txt）。查表：取「当前单次输入 ≥ 档位下限」的所有档里下限最大的那档
    (0, 19, 40), (50000, 18, 39), (100000, 17, 36), (150000, 15, 30),
    (200000, 11, 21), (250000, 10, 19), (300000, 7, 13),
]
UNREAD_DIR = os.environ.get("HANDOFF_UNREAD_DIR") or os.path.join(os.path.dirname(REGISTRY), "unread")
PLACEHOLDER_PREFIX = "【这条较长"
PROJECT_DB = os.environ.get("HANDOFF_PROJECT_DB") or os.path.expanduser("~/.zcode/v2/tasks-index.sqlite")
PROJECT_ROOT = os.environ.get("HANDOFF_PROJECT_ROOT") or os.path.expanduser("~/.zcode/workspace")
CLAIM_MS = 10 * 60 * 1000   # 待接力的棒谁在占位建：这么久没建成，别的会话可以接手
AI_SECTIONS = ["任务目标与总结构", "已完成清单", "未完成与下一步", "口径表", "决策记录"]
HINTS = {
    1: "这个会话要完成什么，分哪几块",
    2: "文件绝对路径＋状态；已经做完的事",
    3: "按顺序列，每步写清在哪做、怎么做",
    4: "术语、数字口径、已经实测的关键数、约束",
    5: "每条写成「- 决定｜依据 #n」，n 是第 0 节的原话编号；没有原话依据的写「AI 自行决定」",
}
# 状态文件的节标题带不带编号都认：按标题里的关键词对号
SECTION_WORDS = {1: ("目标",), 2: ("已完成", "完成情况"), 3: ("未完成", "下一步", "待办"), 4: ("口径",), 5: ("决策", "决定",), 9: ("契约修订",)}   # v2.5.1：第 9 节的标题不带编号、以「契约修订」开头的也当分界（不然事件文字并进前一节）
PROTOCOL = (
    "乙、新棒怎么开工：新棒会话由旧棒自动建（CreateSession），或由用户新开的任意对话自动承接（靠系列登记簿，见 AGENTS.md "
    "审核用量细则 5c），都不需要谁来贴首消息。新棒读完卡片先过第 6 节校验，再按第 3 节从中断处接着做。\n"
    "默认不监管、出现风险信号才升级（Eric 2026-12-03：「取消默认的旧棒监管，改成只在风险信号出现时才升级改」；ScienceClaw 方案 R9；"
    "原「第一个实质步骤做完后报到、等裁决」自 2026-12-03 起取消）：\n"
    "① VERIFY OK 就直接做：不发监管请求、不停下等裁决、不唤醒旧棒；做的是第 3 节里的未完成项，不改目标、口径、已定的决策和权限（要改就是②的风险信号）。\n"
    "② 风险信号：VERIFY FAIL 的每一项都算——带【】的八种（哈希不符、序号不连续、验收测试失败、产物变了、权限无法证明、引用不存在、内部矛盾、无来源修改），"
    "以及原话条数或哈希不符、缺节、决策引用不存在、超体量、卡片被覆盖时的直接报错；"
    "另外三种不用等校验——缺 Eric 的原始要求、要改已定的决策、即将做破坏性或不可逆的操作。\n"
    "③ 升级做法：VERIFY FAIL 先按问题行的提示处理——卡片类的（哈希不符、被覆盖、被改、缺节）按恢复命令运行 restore 再重新 verify；"
    "产物、验收测试、引用类的核对问题行指出的文件（自己这一棒开工后改的属正常）。处理不了（或没有恢复命令）才停手——"
    "运行 python3 ~/.zcode/hooks/handoff_card.py checkin --session 本会话ID --text '<风险信号；结构化差异：卡片说什么、实际是什么；已试过什么；请裁决什么>'，"
    "照脚本输出给旧会话发门铃（SendToSession），同时在回复里向用户报一行；发完立即结束本回合：不做小步骤、不思考、不调用任何工具，等裁决到了再继续"
    "（不要用 WaitSessions 等裁决。Eric 2026-11-30：给旧对话发完裁决就停止思考暂停，等裁决信息发来的再继续——新棒还醒着，裁决就送不进来）。"
    "裁决由脚本送进本会话（钩子注入或门铃），读到后照办。"
    "你没照上面停下、还在思考或跑工具、且此刻没有排队中的输入时，旧棒才会先中断你这一次执行再送裁决（兜底）；被中断的步骤从中断处接着做，已做完的不重做。\n"
    "④ 旧会话收到升级请求（钩子注入或门铃）后运行 python3 ~/.zcode/hooks/handoff_card.py inbox --session 旧会话ID 读取，只裁决两种之一："
    "方向对 → rule --id 编号 --verdict ok --text '一句话结论'；不对 → rule --id 编号 --verdict correct --text '逐条裁决指令'（新棒必须照办）。"
    "裁决由脚本记入本卡第 8 节并送进新棒的信箱；旧会话照脚本输出做：新棒发完升级请求就停了、空闲 → 直接发门铃（它直接开新回合）；"
    "门铃返回 queued＝新棒没停下、还在跑 → 不要再中断它、不要再发，等它这一轮结束（裁决由钩子或哨兵代为投递）；它有排队中的输入就不中断；"
    "兜底（门铃还没发、又明知新棒卡在长思考或长工具里、且它没有排队中的输入）才先中断正忙的新棒、再发门铃（顺序不能反；被拒收就如实告诉用户），"
    "然后即结束回合，不 WaitSessions 新棒。核实新棒报的数字时先自己重算"
    "再下结论；一次裁决即收尾，不复活旧任务、不闲聊、不弹 AskUserQuestion。\n"
    "⑤ 升级往返全程上限＝2次（Eric 2026-11-23：『最多只能两次』），脚本会拒收第 3 次；之后按本卡记录与自查继续。"
    "旧会话迟迟不裁决时，新棒可用 handoff_card.py lastmsg --session <旧会话ID> 看它最后一条输出，"
    "按记录自查自纠并注明未获裁决（不要用 ReadSession 翻页，它从会话开头往后翻，取不到末尾）。\n\n"
    "丙、旧会话发完接力指令后本回合立即结束、不再调用任何工具（它一忙，新棒的升级请求就送不进来）；之后默认没有它的事，"
    "只在收到升级请求时它是裁决者：对照自己的完整上下文判断（必要时 ReadSession 请求方会话核实，其ID在登记簿和请求里），按上面④裁决；"
    "若脚本拒收第3次及以后的请求，只回一句『升级额度已满2次，按HANDOFF.md记录与你的自查继续』。\n"
    "丁、契约（v2.5，2026-12-05）：卡片第 1、4、5 节是契约——G 目标、N 不做什么、Q 未决问题在第 1 节，T 口径、C 硬约束在第 4 节，D 决策在第 5 节——"
    "由脚本从契约基线＋修订事件生成，逐棒逐字沿用；第 2、3 节是进度，每棒重写。新棒：verify 打印的「开工对照」（N／C／D／Q）在第一个实质步骤前对照一次；"
    "打印回锚提醒就把第 0 节原话逐条对一遍契约，有出入以第 0 节为准并告诉用户，要改契约或发现缺 Eric 的原始要求就按②③升级。"
    "旧棒交棒：状态文件只写第 2、3 节（和可选的第 6～9 节），第 1、4、5 节至多照抄、不进卡片；要改契约，在第 9 节「契约修订」追加事件"
    "（每条一个三级标题「### E编号 操作 条目编号」，下面「引文：」「正文：」这类字段一行一个；操作＝ADD、AMEND、REVOKE、RESOLVE、BASELINE_DEFECT、NOCHANGE、ANCHOR），"
    "改变语义的（ADD、AMEND、REVOKE、BASELINE_DEFECT）必须带「引文：」Eric 原话的精确子串（可以去空白，不能转述）和「依据：#n」"
    "（n 是第 0 节原话的编号，引文要出自这几条）；没写依据不登记；引不上＝无来源修改，不生效，relay 当场不登记并说明改法，verify 报【无来源修改】。"
    "修订只追加，已有事件不能改；条目不删，失效的 REVOKE、和原话冲突的记 BASELINE_DEFECT。")
SECTION6 = [
    "- 校验命令：`python3 ~/.zcode/hooks/handoff_card.py verify --session {sid} --workspace {ws}`。输出里有 VERIFY OK 才算通过，通过了就直接做（默认不监管）；"
    "VERIFY FAIL 的每一项都是风险信号：先按问题行的提示处理（卡片类的运行 restore 再重新校验），处理不了才按第 7 节停手升级，不要只凭第 1~5 节的概括开工。",
    "- 交接途中用户又发了消息：旧会话重新运行 relay，已填的状态会保留，原话会刷新。",
    "- 升级走信箱：收信用 `python3 ~/.zcode/hooks/handoff_card.py inbox --session 本会话ID`，旧会话裁决用 `rule`；"
    "旧会话迟迟不裁决时可用 `python3 ~/.zcode/hooks/handoff_card.py lastmsg --session {sid}` 看它最后一条输出。",
]
# verify 没通过时打印的统一提示：每一项都是风险信号；先恢复，修不好才升级（v2.4，Eric 2026-12-03 裁定＋第 2 棒裁决补充）
RISK_HINT = ("  以上每一项都是风险信号（AGENTS.md 审核用量细则 5b；2026-12-03 起默认不监管，风险信号才升级）："
             "卡片类的问题（哈希不符、被覆盖、被改、缺节）先按问题行的恢复命令运行 restore，再重新运行本命令；"
             "产物、验收测试、引用类的问题先核对问题行指出的文件（自己这一棒开工后改的属正常）。处理不了（或没有恢复命令可用）才停手升级——运行 "
             "python3 ~/.zcode/hooks/handoff_card.py checkin --session 本会话ID --text '<风险信号和差异>'，照脚本输出发门铃，并在回复里向用户报一行。")

# 数据库里 role=user 的消息中，由系统插入的文本的开头特征（不是用户本人打的字）
SYSTEM_HEADS = (
    "<task-notification>", "<system-reminder>", "[Request interrupted by user]", "[SYSTEM NOTIFICATION",
    "The user hasn't heard from you in a while", "Instruction files were re-read",
    "The TodoWrite tool hasn't been", "# Environment", "You are powered by",
    "Available agent types", "The following skills are available", "Codebase and user instructions",
    "Today's date is",
    "The date has changed",  # 跨天日期变更提醒（2026-12-10 实测：进链当了 #68，把已登记修订的来源编号整体推移一根棒）
    "<command-name>", "<command-message>", "<local-command-stdout>",
    "The following deferred tools",  # 工具按需加载时系统插入的延迟工具清单（2026-12-03 Studio 本地模型实测：曾被当成用户原话 #2 写进卡片第 0 节）
    "接力监管请求：",  # SendToSession 注入的代理间消息，不是用户本人打的字（2026-11-24 修复：曾被误计为用户原话）
    "【接力令】",  # 脚本生成的接力首消息（2026-11-26：自动建的新棒会把它当第一条用户消息）；「接力令」这个前缀是 12-09 第 3 棒加「【接力令】」时才有的写法，留着会误伤 Eric 打的字（12-09 第 3 棒实测：含这三个字的原话被当成系统文本丢掉）
    "【接力信箱】",  # 脚本生成的门铃（2026-11-27），不是用户本人打的字
    "PostToolUse:", "PreToolUse:",  # 工具调用后注入的钩子文本（2026-11-24 修复：用量阈值的暂停提醒曾被误计为用户原话）
    "<plugin_reference>",  # 用户消息里 @插件 时系统附带的插件能力说明（2026-11-28 修复：被误计为用户原话，且两段文字相同被去重后卡片 9 条、校验 10 条，VERIFY FAIL）
)
SYSTEM_PATTERNS = (re.compile(r"^[A-Za-z]+(?::[A-Za-z]+)? ?hook additional context"),)


CJK = r"\u3000-\u303f\u3400-\u9fff\uff00-\uffef"
TOKEN_RE = re.compile(r"【接力令】token=([0-9a-f]{16})")
# 破坏性命令（所有会话）：不放行，回「ask」要问 Eric（Eric 2026-11-26：「继承＋拦危险命令」；
# Eric 2026-11-30：「破坏型命令，就是破坏型的指令，还有行为都是要问我一下的，其他的无所谓。」）。清单只此一份：给了吗权限钩子 jarvis_perm.py 通过 danger 子命令来问
DANGER = [re.compile(p) for p in (
    r"\brm\s+(-[a-zA-Z]*[rR][a-zA-Z]*\b|--recursive\b)",           # 任何递归删除：rm -r / rm -rf / rm -fr / rm -R
    r"\bsudo\s+[^|;&]*\brm\b",
    r"\bgit\s+reset\s+[^|;&]*--hard\b",
    r"\bgit\s+push\b[^|;&]*(\s-f\b|\s--force\b|\s--force-with-lease\b|\s--delete\b|\s-d\b)",
    r"\bgit\s+clean\s+-[a-zA-Z]*f",
    r"\bgit\s+(checkout\s+--\s|restore\b[^|;&]*(\s\.\s*$|\s--staged\b))",
    r"\bgit\s+(branch\s+-D\b|stash\s+(drop|clear)\b)",
    r"\brsync\b[^|;&]*--delete\b",
    r"\bmkfs(\.[a-z]+)?\b|\bdd\s+if=|\bdiskutil\s+(erase|partition|zero|secureErase)",
    r"\b(shutdown|reboot|halt|poweroff)\b",
    r":\(\)\s*\{\s*:\|:&\s*\};:",
    r"\btruncate\s+-s\b|\bshred\b|\bsfdisk\b|\bfdisk\b",
    r"\bfind\b[^|;&]*(-delete\b|-exec\s+rm\b)",
    r">\s*/dev/(disk|rdisk|sd|hd|nvme)",
    r"\bcrontab\s+-r\b",
)]


# 命令里有这些「转交执行」的东西时，引号里的字也可能被执行，不做单引号豁免
EVALERS = re.compile(r"(^|[\s;|&(`])(-[A-Za-z]*[ce]\s|(eval|exec|ssh|xargs|parallel|env|nohup|sudo|doas|osascript|expect|source|cd)\b)|`|\$\(")


def is_dangerous(cmd):
    """单引号里的字是字面量、执行不了（汇报里提到 rm -rf 不算破坏性命令）；命令里带转交执行的东西就不豁免。"""
    body = cmd if EVALERS.search(cmd) else re.sub(r"'[^']*'", "''", cmd)
    return any(p.search(body) for p in DANGER)


DANGER_WHY = "这条是破坏性命令，要问 Eric（Eric 2026-11-30：「破坏型命令，就是破坏型的指令，还有行为都是要问我一下的，其他的无所谓。」）"


def est_tokens(s):
    cjk = len(re.findall("[" + CJK + "]", s))
    other = len(re.sub(r"\s|[" + CJK + "]", "", s))
    return cjk + (other + 3) // 4


def now():
    return datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def read_stdin(timeout=0.5):
    """读钩子给的 JSON。只等一小会儿：钩子不关 stdin 时绝不能卡住。"""
    try:
        ready, _, _ = select.select([sys.stdin], [], [], timeout)
        return sys.stdin.read() if ready else ""
    except Exception:
        return ""


def open_db():
    if not os.path.exists(DB):
        raise SystemExit(f"找不到数据库：{DB}")
    return sqlite3.connect("file:" + DB + "?mode=ro", uri=True, timeout=2)


def session_row(con, sid):
    """(工作区目录, 权限JSON, 标题)；数据库里没有这个会话则 None。"""
    if not re.fullmatch(r"[A-Za-z0-9_.-]+", sid):
        return None
    return con.execute("SELECT directory, permission, title FROM session WHERE id=?", (sid,)).fetchone()


def session_mode(con, sid):
    """会话当前的权限模式。2026-11-30 查清：实时值在 session_entry 的 runtime/execution_state 那行；session.permission 是建会话时的值，
    用户在界面里手动切换后不变（全库 137 个会话两处不一致，都是 permission=build、execution_state=yolo）。先读实时值；
    没有这张表或这行（测试沙箱、老库）再退回 permission。"""
    if re.fullmatch(r"[A-Za-z0-9_.-]+", sid):
        try:
            row = con.execute("SELECT data FROM session_entry WHERE session_id=? AND type='runtime/execution_state'",
                              (sid,)).fetchone()
            if row and row[0]:
                mode = json.loads(row[0]).get("mode", "")
                if mode:
                    return mode
        except (sqlite3.Error, ValueError):
            pass
    row = session_row(con, sid)
    try:
        return json.loads(row[1]).get("mode", "") if row and row[1] else ""
    except ValueError:
        return ""


def main_model(con, sid):
    row = con.execute(
        """SELECT provider_id || '/' || model_id FROM model_usage WHERE session_id = ? AND input_tokens > 0
           GROUP BY provider_id, model_id ORDER BY COUNT(*) DESC LIMIT 1""", (sid,)).fetchone()
    return row[0] if row else ""


def is_system(text):
    t = text.lstrip()
    return t.startswith(SYSTEM_HEADS) or any(p.search(t) for p in SYSTEM_PATTERNS)


def user_messages(con, sid):
    """取某个会话里用户本人打的字（按时间顺序），同时返回被当成系统插入而跳过的文本开头（供人工核对）。
    依据实际存储格式：用户打的字在每条消息的第一个文本 part；环境块、提醒、通知、钩子注入的文本
    排在它后面，或单独成一条消息。只认第一个文本 part，其余一律当系统文本。"""
    rows = con.execute(
        """SELECT m.sequence, m.time_created, json_extract(p.data,'$.text')
           FROM message m JOIN part p ON p.message_id = m.id
           WHERE m.session_id = ? AND json_extract(m.data,'$.role') = 'user'
             AND json_extract(p.data,'$.type') = 'text'
           ORDER BY m.sequence, p.sequence""",
        (sid,),
    ).fetchall()
    msgs, skipped, cur, first = [], [], None, True
    for mseq, tc, text in rows:
        if cur != mseq:
            cur, first = mseq, True
        if text is None or not text.strip():
            continue
        if first and not is_system(text):
            msgs.append({"seq": mseq, "time": tc, "text": text})
        else:
            skipped.append(text.strip().replace("\n", " ")[:40])
        first = False
    return msgs, skipped


def first_user_texts(con, sid, limit=40):
    """会话最开头的用户侧文本（含系统插入的），用来找接力令。"""
    if not session_row(con, sid):
        return []
    rows = con.execute(
        """SELECT json_extract(p.data,'$.text') FROM message m JOIN part p ON p.message_id = m.id
           WHERE m.session_id = ? AND json_extract(m.data,'$.role') = 'user' AND json_extract(p.data,'$.type') = 'text'
           ORDER BY m.sequence, p.sequence LIMIT ?""", (sid, limit)).fetchall()
    return [r[0] for r in rows if r[0]]


def digest(msgs):
    h = hashlib.sha256()
    for m in msgs:
        h.update(m["text"].encode("utf8"))
        h.update(b"\x00")
    return h.hexdigest()


def block(k, text):
    return f"<!-- msg {k}:start -->\n{text}\n<!-- msg {k}:end -->\n"


def get_block(text, k):
    m = re.search(r"<!-- msg " + str(k) + r":start -->\n(.*?)\n<!-- msg " + str(k) + r":end -->", text, re.S)
    return m.group(1) if m else None


def strip_msg_blocks(text):
    return re.sub(r"<!-- msg \d+:start -->.*?<!-- msg \d+:end -->", "", text, flags=re.S)


def section_num(name):
    for num, words in SECTION_WORDS.items():
        if any(w in name for w in words):
            return num
    return None


def split_sections(text):
    """按二级标题切节，键是序号。标题带编号用编号；不带编号按标题里的词对号。
    对不上号的小标题、同一节重复出现的无编号标题，都不当分界，内容留在原节里（免得节内小标题把整节内容冲掉）。"""
    out, bounds = {}, []
    for m in re.finditer(r"(?m)^#{2,3} +(?:(\d+)[.、．:：] *)?([^#\n]+?) *$", text):
        key = int(m.group(1)) if m.group(1) else section_num(m.group(2).strip())
        if key is None or (not m.group(1) and key in out):
            continue
        out[key] = None
        bounds.append((m.start(), m.end(), key))
    for i, (start, end, key) in enumerate(bounds):
        stop = bounds[i + 1][0] if i + 1 < len(bounds) else len(text)
        out[key] = text[end:stop].strip("\n")
    return out


def stamp(ms):
    return datetime.datetime.fromtimestamp(ms / 1000).strftime("%m-%d %H:%M:%S")


def build_card(sid, ws, title, secs, msgs, moved, generated, relay=None, contract=False):
    n, sha = len(msgs), digest(msgs)
    lines = [
        f"<!-- handoff-card v1 session={sid} generated={generated} -->",
        f"# 交接卡片：{title}",
        "",
        f"> 旧会话ID：`{sid}` ｜ 工作区：`{ws}` ｜ 生成时间：{generated}",
    ]
    if relay:
        lines.append(
            f"<!-- handoff-relay series={relay['series_id']} name={relay['name']} leg={relay['n']} "
            f"next={relay['nxt']} token={relay['token']} mode={relay['mode']} -->")
        lines.append(
            f"> 系列：「{relay['name']}」｜ 第 {relay['n']} 棒（旧会话 `{sid}`）交第 {relay['nxt']} 棒 ｜ "
            f"新棒标题固定＝「{relay['name']}·第{relay['nxt']}棒」 ｜ 链权限＝{relay['mode'] or '未知'}")
    lines += [
        ("> 怎么读：第 0 节是用户原话，由脚本从数据库逐字抽取，是权威。第 1、4、5 节是契约（脚本从契约基线＋修订事件生成，逐棒逐字沿用），"
         "第 2、3 节是旧会话写的进度，属于概括，可能有错。和第 0 节不一致时以第 0 节为准，并当场告诉用户。" if contract else
         "> 怎么读：第 0 节是用户原话，由脚本从数据库逐字抽取，是权威。第 1~5 节是旧会话写的状态，属于概括，可能有错。"
         "两处不一致时以第 0 节为准，并当场告诉用户。"),
        "> 新会话读完先运行第 6 节的校验，看到 VERIFY OK 再开工。",
        "",
        "## 0. 用户原话（逐字，禁止改写）",
        f"<!-- user-msgs:start session={sid} count={n} -->",
    ]
    for k, m in enumerate(msgs, 1):
        head = m["text"][:HEAD_CHARS] + ("…" if len(m["text"]) > HEAD_CHARS else "")
        body = (
            f"【这条较长（{len(m['text'])} 字），全文在同目录 HANDOFF.appendix.md 的 #{k}，开工前先读附录。开头如下：】\n{head}"
            if k in moved else m["text"]
        )
        leg = f"第{m['leg']}棒 ｜ " if m.get("leg") else ""
        lines.append(f"<!-- 消息 #{k} ｜ {leg}{stamp(m['time'])} ｜ {len(m['text'])} 字 -->")
        lines.append(block(k, body))
    moved_txt = ",".join(str(k) for k in sorted(moved)) or "无"
    lines.append(f"<!-- user-msgs:end session={sid} count={n} sha256={sha} moved={moved_txt} -->")
    for num, name in enumerate(AI_SECTIONS, 1):
        lines += ["", f"## {num}. {name}", secs.get(num) or f"（待填：{HINTS[num]}）"]
    lines += ["", "## 6. 校验与取裁决的办法"] + [s.format(sid=sid, ws=ws) for s in SECTION6]
    lines += ["", "## 7. 默认不监管：风险信号与升级协议（照抄，不得改写）", PROTOCOL]
    lines += ["", "## 8. 接力监管记录"] + ruling_lines(relay)
    return "\n".join(lines) + "\n"


def ruling_lines(relay):
    """卡片第 8 节：从系列信箱重建。上一棒卡片里已有的行（含新棒手写的落实情况）原样沿用，信箱里有、卡片里没有的裁决补上。"""
    if not relay:
        return ["（空。每条记录写成：时间｜裁决｜纠正项｜落实情况）"]
    out = [ln for ln in (relay.get("old8") or "").splitlines()
           if ln.strip() and not ln.strip().startswith("（空。") and not ln.startswith("#")]
    for m in sorted((x for x in (relay.get("series") or {}).get("mailbox", []) if x.get("kind") == "ruling"),
                    key=lambda x: x.get("time_ts", 0)):
        if f"<!-- ruling {m['id']} -->" in "\n".join(out):
            continue
        out += [f"<!-- ruling {m['id']} -->",
                f"- {m['time']}｜{'方向正确' if m.get('verdict') == 'ok' else '停：方向纠正'}"
                f"｜纠正项：{'无' if m.get('verdict') == 'ok' else m.get('text', '')}｜落实情况：待第{m['to_leg']}棒回报"]
    return out or ["（空。每条记录写成：时间｜裁决｜纠正项｜落实情况）"]


def chain_messages(con, series, upto):
    """系列里第 1 到第 upto 棒各自会话中用户本人打的字，按棒次、时间排：接力多棒后用户原话一条不丢。"""
    out, seen = [], set()
    for lg in sorted(series["legs"], key=lambda x: x["n"]):
        if lg["n"] > upto or not lg.get("session"):
            continue
        # 只跨棒去重（seen）；同一棒内文字相同的两条原话都保留——用户会连发两条一样的短话，
        # 以前棒内也去重，卡片少一条而 verify 的回退路径（user_messages）不少，必然 VERIFY FAIL（2026-11-28 修复）
        leg_texts = set()
        for m in user_messages(con, lg["session"])[0]:
            leg_texts.add(m["text"])
            if m["text"] in seen:
                continue
            out.append({"seq": m["seq"], "time": m["time"], "text": m["text"], "leg": lg["n"]})
        seen |= leg_texts
    return out


def card_messages(con, sid, card_text=""):
    """卡片第 0 节应当收录的原话：带系列标记的卡片取整条链，其余（旧卡片）只取本会话。"""
    m = re.search(r"<!-- handoff-relay series=(\S+) .*? leg=(\d+) ", card_text)
    if m:
        s = load_reg(quiet=True)["series"].get(m.group(1))
        if s:
            return chain_messages(con, s, int(m.group(2)))
    return user_messages(con, sid)[0]


def generate_card(con, sid, ws, title, state, relay=None, contract=None):
    """生成（或重生成）卡片并落盘。返回卡片路径等信息；超体量时不写盘并报错。"""
    msgs, skipped = user_messages(con, sid)
    if relay:
        msgs = chain_messages(con, relay["series"], relay["n"])
    if not msgs:
        raise SystemExit(f"会话 {sid} 在数据库里没有找到用户原话，无法生成卡片")
    os.makedirs(ws, exist_ok=True)
    card_path = os.path.join(ws, "HANDOFF.md")
    app_path = os.path.join(ws, "HANDOFF.appendix.md")
    secs = {}
    if os.path.isfile(card_path):
        old = open(card_path, encoding="utf8").read()
        if relay and f"handoff-relay series={relay['series_id']} " in old and "## 8. 接力监管记录" in old:
            relay = dict(relay, old8=old.split("## 8. 接力监管记录", 1)[1])   # 上一棒的卡片：第 8 节已有的记录沿用
        head = re.search(r"<!-- handoff-card v1 session=(\S+?) generated=", old)
        if head and head.group(1) == sid:
            secs = {k: v for k, v in split_sections(strip_msg_blocks(old)).items() if k <= 5 and not v.strip().startswith("（待填")}
        else:
            archive = os.path.join(ws, ".handoff-archive")
            os.makedirs(archive, exist_ok=True)
            tag = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
            os.replace(card_path, os.path.join(archive, f"HANDOFF.{tag}.md"))
            if os.path.isfile(app_path):
                os.replace(app_path, os.path.join(archive, f"HANDOFF.appendix.{tag}.md"))
    if contract:
        # v2.5：第 1、4、5 节是契约，脚本照契约渲染；状态文件只提供进度两节（第 2、3 节）
        secs.update(contract["secs"])
    if state:
        if not os.path.isfile(state):
            raise SystemExit(f"找不到状态文件：{state}")
        got = split_sections(open(state, encoding="utf8").read())
        secs.update({k: v for k, v in got.items() if (2 <= k <= 3 if contract else 1 <= k <= 5) and v.strip()})
        missing = [AI_SECTIONS[k - 1] for k in ((2, 3) if contract else range(1, 6))
                   if k not in secs or secs[k].strip().startswith("（待填")]
        if missing:
            raise SystemExit(
                "状态文件里认不出这几节（每节请用一个二级标题开头，如「## 1. 任务目标与总结构」，标题不带编号也行）："
                + "、".join(missing))
    _up = (relay.get("series") or {}).get("mode_upgraded") if relay else None
    if isinstance(_up, dict):
        # v2.1.5：系列权限的升级写进决策记录（脚本加的一条，不带原话编号）；重新生成时不重复加
        _key = f"系列权限由 {_up.get('from') or '未知'} 升为 yolo"
        if _key not in (secs.get(5) or ""):
            secs[5] = (secs.get(5) or "").rstrip("\n") + "\n" + (
                f"- 决定｜{_key}（只升不降）｜依据：第 {_up.get('leg')} 棒会话 {_up.get('session')} 当前的权限模式是 yolo"
                f"（Eric 在界面里手动切的，脚本 v2.1.5 在 {_up.get('at')} 接力时读到）。以后各棒按 yolo 系列自动放行工具调用（子代理跟着放行），破坏性命令要问 Eric；"
                "平台给新棒的模式仍是变更前确认，界面上要改字样得手动切")
    sizes = {k: est_tokens(m["text"]) for k, m in enumerate(msgs, 1)}
    total, moved = sum(sizes.values()), set()
    for k in sorted(sizes, key=lambda x: (-sizes[x], x)):
        if total <= VERBATIM_BUDGET:
            break
        moved.add(k)
        total -= sizes[k]
    generated = now()
    if not title:
        row = session_row(con, sid)
        title = ((row[2] if row and row[2] else "") or "接力")[:18] + f"·{generated}"
    card = build_card(sid, ws, title, secs, msgs, moved, generated, relay, contract=bool(contract))
    if est_tokens(card) > CARD_TOKENS:
        raise SystemExit(f"卡片约 {est_tokens(card)} token，超过上限 {CARD_TOKENS}：" + ("按这个顺序精简后重试（本次未写盘）：①第 2 节压成汇总；②第 3 节只留下一步；第 1、4、5 节是契约、不在这里删改，失效的条目用第 9 节的 REVOKE（带原话引文）" if contract else "请精简状态文件后重试（本次未写盘）"))
    open(card_path, "w", encoding="utf8").write(card)
    if moved:
        app = [f"<!-- handoff-appendix v1 session={sid} -->", "# 交接卡片附录：挪出来的用户原话全文（逐字）", ""]
        for k in sorted(moved):
            app.append(f"<!-- 消息 #{k} ｜ {stamp(msgs[k - 1]['time'])} ｜ {len(msgs[k - 1]['text'])} 字 -->")
            app.append(block(k, msgs[k - 1]["text"]))
        open(app_path, "w", encoding="utf8").write("\n".join(app) + "\n")
    elif os.path.isfile(app_path):
        os.remove(app_path)
    return {"path": card_path, "msgs": len(msgs), "moved": sorted(moved), "tokens": est_tokens(card), "skipped": skipped,
            "list": [(m.get("leg", 0), stamp(m["time"]), len(m["text"]), m["text"].strip().splitlines()[0][:26]) for m in msgs],
            "contract": contract["snapshot"] if contract else None}


def verify_card(con, sid, ws):
    """返回（问题清单，逐字一致条数，原话条数，卡片token数）。"""
    card_path = os.path.join(ws, "HANDOFF.md")
    if not os.path.isfile(card_path):
        raise SystemExit(f"找不到卡片：{card_path}")
    card = open(card_path, encoding="utf8").read()
    problems = []
    head = re.search(r"<!-- handoff-card v1 session=(\S+?) generated=", card)
    if not head:
        raise SystemExit("卡片开头没有 handoff-card 标记，不是本工具生成的卡片")
    card_sid = head.group(1)
    if sid and card_sid != sid:
        raise SystemExit(f"卡片属于会话 {card_sid}，与指定的 {sid} 不是同一个")
    msgs = card_messages(con, card_sid, card)
    m = re.search(r"<!-- user-msgs:start session=\S+ count=(\d+) -->", card)
    n_card = int(m.group(1)) if m else -1
    if n_card != len(msgs):
        problems.append(f"数据库里有 {len(msgs)} 条用户原话，卡片收录了 {n_card} 条：旧会话需要重新运行 relay")
    app_path = os.path.join(ws, "HANDOFF.appendix.md")
    app = open(app_path, encoding="utf8").read() if os.path.isfile(app_path) else ""
    ok = 0
    for k, msg in enumerate(msgs, 1):
        blk = get_block(card, k)
        if blk is None:
            problems.append(f"第 {k} 条原话在卡片里找不到")
        elif blk.startswith(PLACEHOLDER_PREFIX):
            if get_block(app, k) != msg["text"]:
                problems.append(f"第 {k} 条原话的附录全文与数据库不一致")
            else:
                ok += 1
        elif blk != msg["text"]:
            problems.append(f"第 {k} 条原话与数据库不一致：{msg['text'][:20]}…")
        else:
            ok += 1
    ms = re.search(r"sha256=([0-9a-f]{64})", card)
    if not ms or ms.group(1) != digest(msgs):
        problems.append("原话块的哈希与数据库不符")
    secs = split_sections(strip_msg_blocks(card))
    for num in range(1, 9):
        if num not in secs:
            problems.append(f"缺少第 {num} 节")
    for num in range(1, 6):
        c = secs.get(num, "").strip()
        if not c or c.startswith("（待填"):
            problems.append(f"第 {num} 节还没填")
    if f"旧会话ID：`{card_sid}`" not in card:
        problems.append("卡片里的旧会话ID与实际不符")
    for ref in re.findall(r"#(\d+)", secs.get(5, "")):
        if not 1 <= int(ref) <= len(msgs):
            problems.append(f"第 5 节引用了不存在的原话编号 #{ref}")
    tok = est_tokens(card)
    if tok > CARD_TOKENS:
        problems.append(f"卡片约 {tok} token，超过上限 {CARD_TOKENS}")
    return problems, ok, len(msgs), tok


# ———— 系列登记簿 ————


def new_reg():
    return {"version": 2, "series": {}, "by_session": {}}


@contextlib.contextmanager
def registry_lock():
    os.makedirs(os.path.dirname(REGISTRY), exist_ok=True)
    lock = REGISTRY + ".lock"
    deadline = time.time() + 5
    while True:
        try:
            os.mkdir(lock)
            break
        except FileExistsError:
            if time.time() > deadline:
                raise SystemExit("系列登记簿被占用超过 5 秒，稍后重试")
            try:
                if time.time() - os.path.getmtime(lock) > 10:
                    os.rmdir(lock)   # 持锁进程已不在，清掉残锁
            except OSError:
                pass
            time.sleep(0.02)
    try:
        yield
    finally:
        try:
            os.rmdir(lock)
        except OSError:
            pass


def load_reg(quiet=False):
    try:
        with open(REGISTRY, encoding="utf8") as f:
            reg = json.load(f)
    except FileNotFoundError:
        return new_reg()
    except (OSError, ValueError) as e:
        if quiet:
            return new_reg()
        raise SystemExit(f"系列登记簿读不出来：{REGISTRY}（{e}）")
    reg.setdefault("series", {})
    reg.setdefault("by_session", {})
    return reg


def save_reg(reg):
    pend = [lg.get("created_ts", 0) for x in reg["series"].values() if x.get("status") == "active"
            for lg in x["legs"] if lg.get("status") == "pending"]
    reg["pending_since_ts"] = min(pend) if pend else 0   # 最早的待接力棒何时到线：钩子据此跳过更早出生的老会话
    tmp = f"{REGISTRY}.tmp.{os.getpid()}"
    with open(tmp, "w", encoding="utf8") as f:
        json.dump(reg, f, ensure_ascii=False, indent=1)
    os.replace(tmp, REGISTRY)
    rewrite_allow(reg)


def leg_inherits(s, lg):
    """这根棒是否沿用系列的 yolo（放行名单和 allow 共用这一个判断）。活动系列、系列是 yolo、这根棒有会话——首棒也算
    （v2.2 权限热修 2026-11-30：CreateSession 建的首棒是 build，它的子代理也按 build 建，原来只从第 2 棒起就漏掉了），并且：
    ① 棒是 active；或 ② 棒刚交棒（handed_off）一律沿用（12-10 权限线：整个系列只升不降，Eric 12-10 原话见 C1 注）——交棒后的改名、
    裁决都要这根棒自己跑工具。2026-11-28 查清：旧棒 relay 一跑完就被移出名单，这些调用掉进审批，排队的门铃被压了 18 小时。
    系列已关闭的、系列不是 yolo 的，照旧不放行（关闭系列的存量棒靠「点过」记录放行；12-10 权限线）。"""
    if s.get("status") != "active" or s.get("mode") != "yolo" or not lg.get("session"):
        return False
    if lg.get("status") == "active":
        return True
    if lg.get("status") != "handed_off":
        return False
    # 权限线 2026-12-10：交过棒的老棒一律沿用系列 yolo、只升不降（Eric 12-10：「一旦我在这个系列中我点了一个完全访问，整个系列全都完全访问」）。
    # 原来只认「下一棒 pending/active」：中间交过棒的（本地模型稳定性 9~16 棒）被平台弹回变更前确认后掉回审批，12-10 18:47~19:40 被交回审批 35 次。
    return True


def rewrite_allow(reg):
    """放行名单＝沿用系列 yolo 的棒（判断只在 leg_inherits 里）。首棒是用户自己开的会话，不介入。"""
    ids = set()
    for s in reg["series"].values():
        for lg in s["legs"]:
            if leg_inherits(s, lg):
                ids.add(lg["session"])
    os.makedirs(os.path.dirname(ALLOW_FILE), exist_ok=True)
    tmp = ALLOW_FILE + ".tmp"
    with open(tmp, "w", encoding="utf8") as f:
        f.write("".join(i + "\n" for i in sorted(ids)))
    os.replace(tmp, ALLOW_FILE)


def update_registry(fn, quiet=False):
    """加锁→重读→改→写盘，fn(reg) 的返回值原样返回。钩子路径（quiet）下任何失败都吞掉返回 None。"""
    try:
        with registry_lock():
            reg = load_reg(quiet=quiet)
            r = fn(reg)
            save_reg(reg)
            return reg, r
    except SystemExit:
        if quiet:
            return None
        raise


def find_series(reg, key):
    """按系列 ID 或系列名找系列，返回 (系列ID, 系列)；找不到或重名时明确报错。"""
    if key in reg["series"]:
        return key, reg["series"][key]
    hits = [(k, s) for k, s in reg["series"].items() if s.get("name") == key]
    if len(hits) == 1:
        return hits[0]
    if not hits:
        raise SystemExit(f"登记簿里没有系列「{key}」，可用 status 查看")
    raise SystemExit(f"有 {len(hits)} 个系列都叫「{key}」，请用系列 ID：" + "、".join(k for k, _ in hits))


def leg_info(reg, sid):
    hit = reg["by_session"].get(sid)
    if not hit or hit["series"] not in reg["series"]:
        return None
    s = reg["series"][hit["series"]]
    for lg in s["legs"]:
        if lg["n"] == hit["leg"]:
            return s, lg
    return None


def pending_legs(reg):
    out = []
    for key, s in reg["series"].items():
        if s.get("status") != "active":
            continue
        for lg in s["legs"]:
            if lg.get("status") == "pending":
                out.append((key, s, lg))
    return sorted(out, key=lambda x: x[2].get("created_ts", 0), reverse=True)


def bind(reg, series_key, leg, sid, workspace=""):
    """把会话 sid 登记为某根待接棒的承接者。同一会话重复登记同一棒不算错。"""
    cur = reg["by_session"].get(sid)
    if cur:
        if cur["series"] == series_key and cur["leg"] == leg["n"]:
            return False
        other = reg["series"].get(cur["series"], {})
        raise SystemExit(f"会话 {sid} 已经是「{other.get('name', '?')}」第{cur['leg']}棒，不能再登记为别的棒")
    used = leg.get("consumed") or {}
    if used.get("session") and used.get("session") != sid:
        raise SystemExit(f"handoff_id {leg.get('handoff_id') or '（旧格式）'} 已被会话 {used['session']} 消费（{used.get('at')}）："
                         "这根棒已经建成，拒绝重复建棒")
    if leg.get("status") != "pending":
        raise SystemExit(f"「{reg['series'][series_key]['name']}」第{leg['n']}棒不在待接力状态（现状：{leg.get('status')}）")
    leg.update({"session": sid, "status": "active", "token": "", "bound_token": leg.get("token") or "", "started": now(),
                "started_ts": int(time.time() * 1000), "workspace": workspace, "claim": None,
                "consumed": {"session": sid, "at": now(), "handoff_id": leg.get("handoff_id") or ""}})
    reg["by_session"][sid] = {"series": series_key, "leg": leg["n"]}
    return True


def bind_by_token(reg, con, sid, payload=""):
    """会话开头（或钩子送来的文本）里带着某根待接棒的接力令 → 当场登记。返回是否登记了。"""
    pend = pending_legs(reg)
    if not pend:
        return False
    toks = {lg.get("token"): (key, lg) for key, _s, lg in pend if lg.get("token")}
    found = None
    for text in [payload] + first_user_texts(con, sid):
        m = TOKEN_RE.search(text or "")
        if m and m.group(1) in toks:
            found = toks[m.group(1)]
            break
    if not found:
        return False
    key, lg = found
    row = session_row(con, sid)
    bind(reg, key, lg, sid, row[0] if row and row[0] else "")
    return True


def first_user_message(con, sid):
    """本会话首条用户消息 → (有没有, 文本)。只取最早一条不是钩子插入的用户消息；会话在库里一条消息都没有 → (False, "")。"""
    row = con.execute(
        """SELECT m.id FROM message m WHERE m.session_id = ? AND json_extract(m.data,'$.role') = 'user'
           AND json_extract(m.data,'$.synthetic') IS NOT 1 ORDER BY m.sequence LIMIT 1""", (sid,)).fetchone()
    if not row:
        return con.execute("SELECT 1 FROM message WHERE session_id = ? LIMIT 1", (sid,)).fetchone() is not None, ""
    return True, "\n".join(r[0] for r in con.execute(
        """SELECT json_extract(p.data,'$.text') FROM part p WHERE p.message_id = ? AND json_extract(p.data,'$.type') = 'text'
           ORDER BY p.sequence""", (row[0],)) if r[0])


def taken_leg(reg, con, tok, sid):
    """带着令牌 tok 到达的会话 sid 是不是重复会话（Eric 2026-11-28 定：重复会话由钩子叫停）。
    tok 对应的棒已被别的会话承接 → 返回 (系列, 棒)；还在待接力（不管谁在占位）、被本会话承接、没带令牌 → None。
    登记簿里查不到这个令牌（v2.1.3 之前承接的棒，那时承接后令牌就清了）→ 查用量库：输入里带同一个令牌的别的会话，在登记簿里是某根棒，就算已被承接。"""
    if not tok:
        return None
    for s in reg["series"].values():
        for lg in s["legs"]:
            if tok in (lg.get("token"), lg.get("bound_token")):
                return (s, lg) if lg.get("session") and lg.get("session") != sid and lg.get("status") != "pending" else None
    for r in con.execute("SELECT DISTINCT session_id FROM session_input WHERE payload LIKE ? AND session_id <> ?",
                         ("%【接力令】token=" + tok + "%", sid)):
        info = leg_info(reg, r[0])
        if info:
            return info
    return None


def list_projects():
    """项目列表（只读）：[{id, name, root, updated}]，与 ListProjects 同一张表。读不出来就当没有项目。"""
    try:
        con = sqlite3.connect("file:" + PROJECT_DB + "?mode=ro", uri=True, timeout=3)
        try:
            rows = con.execute(
                """SELECT p.project_id, p.name, COALESCE(r.root_path, ''), p.updated_at
                   FROM projects p LEFT JOIN project_roots r ON r.project_id = p.project_id AND r.is_primary = 1
                   WHERE p.host_id = 'local' AND p.deleted = 0 ORDER BY p.updated_at DESC""").fetchall()
        finally:
            con.close()
    except sqlite3.Error:
        return []
    return [{"id": a, "name": b, "root": c, "updated": d} for a, b, c, d in rows]


_NAME_NOISE = re.compile(r"[\s\-_·•・,，.。:：;；/\\|｜()（）\[\]【】「」『』\"'“”‘’!！?？~～+&=*@#]+")


def norm_name(s):
    return _NAME_NOISE.sub("", (s or "").lower())


def common_run(a, b):
    """两个名字最长的一段公共连续字符。"""
    best = ""
    for i in range(len(a)):
        for j in range(len(b)):
            k = 0
            while i + k < len(a) and j + k < len(b) and a[i + k] == b[j + k]:
                k += 1
            best = best if k <= len(best) else a[i:i + k]
    return best


def match_project(name, projects):
    """按名字给系列找项目：去掉空白和标点后，同名＞互相包含＞共有连续 4 个字以上。并列第一算定不下来。
    返回 (项目或 None, 说明)。"""
    a = norm_name(name)
    scored = []
    for p in projects:
        b = norm_name(p["name"])
        if not a or not b:
            continue
        if a == b:
            scored.append((100, "同名", p))
        elif (a in b or b in a) and min(len(a), len(b)) >= 2:
            scored.append((90, "名字互相包含", p))
        elif len(common_run(a, b)) >= 4:
            scored.append((60, "共有「" + common_run(a, b) + "」", p))
    if not scored:
        return None, "没有名字对得上的项目"
    top = max(x[0] for x in scored)
    best = [x for x in scored if x[0] == top]
    if len(best) > 1:
        return None, "有 " + str(len(best)) + " 个项目并列匹配（" + "、".join(x[2]["name"] for x in best) + "），定不下来"
    return best[0][2], "匹配项目「" + best[0][2]["name"] + "」（" + best[0][1] + "）"


def create_project(name):
    """新建项目。2026-11-24 实测：直接写项目表，ListProjects 立即可见、CreateSession 可用。返回项目ID。"""
    con = sqlite3.connect(PROJECT_DB, timeout=10)
    try:
        row = con.execute("SELECT project_id FROM projects WHERE host_id='local' AND name=? AND deleted=0", (name,)).fetchone()
        if row:
            return row[0]
        pid = str(uuid.uuid4())
        ts = int(time.time() * 1000)
        pos = (con.execute("SELECT MIN(position) FROM projects").fetchone()[0] or 0) - 1
        root = os.path.join(PROJECT_ROOT, pid)
        os.makedirs(root, exist_ok=True)
        con.execute("INSERT INTO projects(project_id,host_id,name,name_overridden,position,pinned,pinned_at,deleted,deleted_at,created_at,updated_at) "
                    "VALUES(?,'local',?,1,?,0,NULL,0,NULL,?,?)", (pid, name, pos, ts, ts))
        con.execute("INSERT INTO project_roots(project_id,root_path,position,is_primary) VALUES(?,?,0,1)", (pid, root))
        con.commit()
        return pid
    finally:
        con.close()


def project_of_path(path, projects):
    """一个目录落在哪个项目里（项目根或它的子目录）。临时对话目录是 ~/.zcode/workspace/draft-…，不在任何项目里。"""
    if not path:
        return None     # 空路径不能当「当前目录」：否则运行脚本的目录会替这根棒选项目（2026-11-27 上线时实测：Muse 第2棒被定到 zcode改装）
    try:
        real = os.path.realpath(path)
    except OSError:
        return None
    best = None
    for p in projects:
        root = (p.get("root") or "").rstrip("/")
        if root and (real == root or real.startswith(root + "/")) and (best is None or len(root) > len(best["root"])):
            best = p
    return best


def resolve_project(hint, series, cwd, card_dir):
    """接力用哪个项目：--project 指定 → 系列已记的 → 会话目录或卡片目录所在的 → 按系列名匹配 → 以系列名新建。
    hint 是 --project（项目ID或项目名）；返回 (项目, 说明)。"""
    projects = list_projects()
    if hint:
        hit = next((p for p in projects if p["id"] == hint or p["name"] == hint), None)
        if not hit:
            raise SystemExit(f"--project 指的项目「{hint}」不存在（以 ListProjects 为准，可以给项目ID或项目名）")
        return hit, f"按 --project 用项目「{hit['name']}」"
    old = series.get("project") or ""
    kept = next((p for p in projects if p["id"] == old), None)
    if kept:
        return kept, f"沿用系列已记的项目「{kept['name']}」"
    for d in (cwd, card_dir):
        inpath = project_of_path(d, projects)
        if inpath:
            return inpath, f"目录在项目「{inpath['name']}」里"
    hit, why = match_project(series["name"], projects)
    if hit:
        return hit, "按系列名" + why
    pid = create_project(series["name"])
    return ({"id": pid, "name": series["name"], "root": os.path.join(PROJECT_ROOT, pid), "updated": 0},
            f"{why} → 已新建项目「{series['name']}」")


def live_claim(lg):
    """这根待接力的棒现在有没有人在占位建。"""
    c = lg.get("claim") or {}
    return bool(c) and time.time() * 1000 - c.get("ts", 0) < CLAIM_MS


def print_build(s, lg, first):
    """建棒三步里的后两步：relay 和 build 共用，两条路的参数、标题一个样。first 是首消息全文。"""
    print("② 自动建棒：CreateSession，参数原样用：")
    print(f"   project={{\"kind\":\"app\",\"projectId\":\"{lg['project']}\",\"sourceServerId\":\"local\"}}"
          + (f"\n   model=\"{lg['model']}\"" if lg.get("model") else ""))
    print("   prompt＝下面两条线之间的全文")
    print("-----接力令开始-----")
    print(first, end="")
    print("-----接力令结束-----")
    print(f"③ 建成后（CreateSession 返回的 session.sessionId）：RenameSession 新会话 → 标题「{leg_title(s, lg['n'])}」；"
          f"再运行 python3 ~/.zcode/hooks/handoff_card.py adopt --session 新会话ID --token {lg['token']}。")
    print("   CreateSession 失败：不重试、不换项目，运行下面的命令放弃占位（任何会话读到登记簿会自动补建，不需要用户操作），再向用户报一行：")
    print(f"   python3 ~/.zcode/hooks/handoff_card.py build --session 本会话ID --release --token {lg['token']}")


def pend_note(lg, projects):
    """status 用：待接力的棒定没定项目、谁在占位建。"""
    name = next((p["name"] for p in projects if p["id"] == lg.get("project")), "")
    c = lg.get("claim") or {}
    return (f"｜项目「{name}」" if name else "｜未定项目") + (f"｜{c.get('session')} 在占位建" if live_claim(lg) else "｜没人占位")


def leg_title(series, n):
    return f"{series['name']}·第{n}棒"


def unread_flag(sid, on):
    """收件人的未读标记：有信＝文件存在。钩子包装脚本只查这个文件，判断有没有信是零成本的。"""
    try:
        os.makedirs(UNREAD_DIR, exist_ok=True)
        path = os.path.join(UNREAD_DIR, sid)
        if on:
            open(path, "w").write(now())
        elif os.path.exists(path):
            os.remove(path)
    except OSError:
        pass


def mailbox(reg, series):
    return series.setdefault("mailbox", [])


def leg_session(series, n):
    return next((lg.get("session") or "" for lg in series["legs"] if lg["n"] == n), "")


def post(reg, series, kind, from_leg, to_leg, text, verdict=""):
    """往系列信箱投一封信，并给收件那一棒的会话挂未读标记。返回信的编号。"""
    mb = mailbox(reg, series)
    mid = f"m{len(mb) + 1}"
    mb.append({"id": mid, "kind": kind, "from_leg": from_leg, "to_leg": to_leg, "time": now(),
               "time_ts": int(time.time() * 1000), "text": text, "verdict": verdict, "read_ts": 0})
    if leg_session(series, to_leg):
        unread_flag(leg_session(series, to_leg), True)
    return mid


def take_unread(reg, sid):
    """取出发给某会话那一棒的未读信并标为已读。"""
    info = leg_info(reg, sid)
    if not info:
        return []
    out = [m for m in mailbox(reg, info[0]) if m["to_leg"] == info[1]["n"] and not m.get("read_ts")]
    for m in out:
        m["read_ts"] = int(time.time() * 1000)
    if out:
        unread_flag(sid, False)
    return out


def emit(text):
    print(json.dumps({"additionalContext": text}, ensure_ascii=False))


def age_of(ts):
    mins = max(0, int((time.time() * 1000 - ts) / 60000))
    return f"{mins // 60} 小时 {mins % 60} 分钟前" if mins >= 60 else f"{mins} 分钟前"


# ———— 检查点（v2.3，2026-12-03 规则体检·第 2 棒，ScienceClaw 方案 R8）————
# 每次接力只出一个不可变检查点（独占创建、落盘即只读），登记簿在同一把锁里把 active_checkpoint 指向它；
# 新棒开工先过恢复验收（哈希、序号和哈希链、卡片与检查点一致、已完成的产物、引用的文件、验收测试、权限取自系列登记簿）。
# 同一个 handoff_id 只能被消费一次：bind 记 consumed，adopt / build 对已消费的 handoff_id 拒绝重复建棒。

CP_SCHEMA = 1
CP_HASH_CAP = 256 * 1024 * 1024   # 产物超过这么大就不算哈希，只记大小（渲染产物可能很大）
CP_TEST_TIMEOUT = 300              # 验收测试单条超时（秒）
CP_TEST_TOTAL = 900                # 验收测试合计超时（秒）
# 状态文件各节里写到的绝对路径和 ~/ 路径：到空白、全角标点、省略号、引号、括号为止（中文文件名要留着）
CP_PATH_RE = re.compile(r"(?:/Users/|/Volumes/|/private/|/tmp/|~/)[^\s\u3000-\u303f\uff00-\uffef\u2026`'\"<>|,;:()\[\]{}*]+")
CP_FIELDS = ("schema_version", "series_id", "checkpoint_seq", "handoff_id", "created_at", "creator_session_id",
             "previous_checkpoint_hash", "user_request_refs", "goal", "non_goals", "hard_constraints", "acceptance_tests",
             "completed", "open_obligations", "next_action", "decisions_and_rationale", "failed_attempts", "evidence_refs",
             "environment_and_versions", "permission_state", "known_risks", "card_hash")


def cp_dir():
    """检查点放登记簿旁边的 checkpoints/<系列ID>/（测试里登记簿换了目录，检查点跟着走，不碰线上）。"""
    return os.environ.get("HANDOFF_CHECKPOINT_DIR") or os.path.join(os.path.dirname(REGISTRY), "checkpoints")


def file_hash(path, algo="sha256"):
    h = hashlib.new(algo)
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def cp_hash(cp):
    body = {k: v for k, v in cp.items() if k != "card_hash"}
    return hashlib.sha256(json.dumps(body, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf8")).hexdigest()


def card_core(card):
    """卡片里不随裁决变的部份：第 8 节（监管记录）之后不算——rule 会往第 8 节追加裁决。"""
    i = card.find("\n## 8. ")
    return card if i < 0 else card[:i]


def cp_items(text):
    """一节里按条列出的内容（去掉「- 」「1. 」这类记号）；没按条写的非空行照收。"""
    out = []
    for ln in (text or "").splitlines():
        s = ln.strip()
        if s:
            m = re.match(r"^(?:[-*•]|\d[0-9]*[.、)）])\s*", s)
            out.append(s[m.end():] if m else s)
    return out


def cp_trim(p):
    """路径后面紧跟中文（「…/x.md第 3 节」）会被当成路径的一部份：路径不存在就一个个去掉结尾的汉字，直到它存在。"""
    if os.path.exists(os.path.expanduser(p)):
        return p
    while re.search(r"[\u3400-\u9fff]$", p):
        p = p[:-1]
        if os.path.exists(os.path.expanduser(p)):
            break
    return p


def cp_paths(text):
    out = []
    for m in CP_PATH_RE.finditer(text or ""):
        p = cp_trim(m.group(0).rstrip(".,;"))
        if len(p) > 4 and p not in out:
            out.append(p)
    return out


def cp_describe(p):
    """relay 时这个路径的样子：文件记 sha256（太大的只记大小），目录只记存在，当时就不存在的记一笔。"""
    q = os.path.expanduser(p.rstrip("/"))
    d = {"path": p}
    if os.path.isfile(q):
        size = os.path.getsize(q)
        if size <= CP_HASH_CAP:
            d.update(kind="file", size=size, sha256=file_hash(q))
        else:
            d.update(kind="file", size=size, verification=f"超过 {CP_HASH_CAP >> 20}MB，只比大小")
    elif os.path.isdir(q):
        d.update(kind="dir")
    else:
        d.update(kind="missing")
    return d


def hook_versions():
    """relay 时钩子文件各是哪一版（恢复验收只报不拦：脚本更新是常事）。"""
    out = {"python": sys.version.split()[0], "platform": platform.platform()}
    d = os.path.dirname(os.path.abspath(__file__))
    for name in ("handoff_card.py", "handoff_hook.sh", "session_limit_check.sh", "handoff_perm.sh"):
        p = os.path.join(d, name)
        out[name + ".md5"] = file_hash(p, "md5") if os.path.isfile(p) else None
    return out


def build_checkpoint(series_key, s, n, nxt, token, sid, info, state, fm_path, my_mode):
    """从刚生成并校验过的卡片和状态文件拼出检查点。第 1～5 节是旧棒写的状态，原样进检查点；
    第 6 节（验收测试）、第 7 节（踩过的坑和失败的尝试）、第 8 节（已知风险）是状态文件里可选的，不进卡片、只进检查点。"""
    card = open(info["path"], encoding="utf8").read()
    secs = split_sections(strip_msg_blocks(card))
    extra = split_sections(open(state, encoding="utf8").read()) if state and os.path.isfile(state) else {}
    app_path = os.path.join(os.path.dirname(info["path"]), "HANDOFF.appendix.md")
    prev = s.get("active_checkpoint") or {}
    if prev.get("seq") == nxt and "previous_checkpoint_hash" in prev:
        # 同一根棒重新 relay：接替的是被作废的那个检查点，前驱照它的前驱算，链条才不会断
        prev = {"card_hash": prev.get("previous_checkpoint_hash"), "seq": prev.get("previous_checkpoint_seq")}
    done, refs = [], []
    for p in cp_paths(secs.get(2, "")):
        d = cp_describe(p)
        done.append({"artifact_path": p, "hash": d.get("sha256"), "kind": d["kind"], "size": d.get("size"),
                     "verification": d.get("verification") or {"file": "sha256，relay 时算", "dir": "目录，只查存在",
                                                               "missing": "relay 时就不存在，不算产物"}[d["kind"]]})
    taken = {x["artifact_path"] for x in done}
    for num in (1, 3, 4, 5):
        for p in cp_paths(secs.get(num, "")):
            if p not in taken:
                taken.add(p)
                refs.append(cp_describe(p))
    words = [ln.strip() for num in (1, 3, 4, 5) for ln in secs.get(num, "").splitlines() if "不做" in ln]
    cp = {
        "schema_version": CP_SCHEMA,
        "series_id": series_key,
        "series_name": s["name"],
        "checkpoint_seq": nxt,
        "from_leg": n,
        "to_leg": nxt,
        "handoff_id": hashlib.sha256(f"{series_key}|{nxt}|{token}".encode("utf8")).hexdigest()[:16],
        "created_at": now(),
        "creator_session_id": sid,
        "previous_checkpoint_hash": prev.get("card_hash"),
        "previous_checkpoint_seq": prev.get("seq"),
        "user_request_refs": {
            "count": info["msgs"],
            "digest": (re.search(r"sha256=([0-9a-f]{64})", card) or [None, ""])[1],
            "card": {"path": info["path"], "sha256_core": hashlib.sha256(card_core(card).encode("utf8")).hexdigest()},
            "appendix": {"path": app_path, "sha256": file_hash(app_path)} if os.path.isfile(app_path) else None,
            "first_message": {"path": fm_path, "sha256": file_hash(fm_path)},
            "state_file": {"path": os.path.abspath(state), "sha256": file_hash(state)} if state and os.path.isfile(state) else None,
        },
        "goal": secs.get(1, ""),
        "non_goals": "\n".join(words),
        "hard_constraints": secs.get(4, ""),
        "acceptance_tests": cp_items(extra.get(6, "")),
        "completed": done,
        "completed_text": secs.get(2, ""),
        "open_obligations": secs.get(3, ""),
        "next_action": (cp_items(secs.get(3, "")) or [""])[0],
        "decisions_and_rationale": secs.get(5, ""),
        "failed_attempts": (extra.get(7) or "").strip(),
        "evidence_refs": refs,
        "environment_and_versions": hook_versions(),
        "permission_state": {"series_mode": s.get("mode") or "", "creator_mode": my_mode or "",
                             "source": "系列登记簿 series.json 里系列的 mode（只升不降）；卡片和首消息里的字样不算数"},
        "known_risks": (extra.get(8) or "").strip(),
        "card_text": card,
        "appendix_text": open(app_path, encoding="utf8").read() if os.path.isfile(app_path) else "",
        "first_message_text": open(fm_path, encoding="utf8").read(),
        "contract": info.get("contract"),   # v2.5：契约快照（基线、事件、哈希、原话覆盖、回锚）；没有契约的旧系列是 None
    }
    cp["card_hash"] = cp_hash(cp)
    return cp


def write_checkpoint(cp):
    """独占创建（同名文件已存在就失败，绝不覆盖），落盘即只读。返回路径；登记簿由调用方在同一把锁里指向它。"""
    d = os.path.join(cp_dir(), cp["series_id"])
    os.makedirs(d, exist_ok=True)
    path = os.path.join(d, f"cp-{cp['checkpoint_seq']:03d}-{cp['handoff_id']}.json")
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o400)
    with os.fdopen(fd, "w", encoding="utf8") as f:
        json.dump(cp, f, ensure_ascii=False, indent=1)
        f.flush()
        os.fsync(f.fileno())
    return path


def load_checkpoint(path):
    """读检查点并核自哈希。返回 (检查点 或 None, 问题清单)。"""
    try:
        with open(path, encoding="utf8") as f:
            cp = json.load(f)
    except (OSError, ValueError) as e:
        return None, [f"【哈希不符】检查点读不出来：{path}（{e.__class__.__name__}）"]
    if not isinstance(cp, dict) or cp.get("schema_version") != CP_SCHEMA or any(k not in cp for k in CP_FIELDS):
        return None, [f"【哈希不符】检查点缺字段，或 schema_version 不是 {CP_SCHEMA}：{path}"]
    probs = [] if cp.get("card_hash") == cp_hash(cp) else [f"【哈希不符】检查点的 card_hash 与内容对不上：{path}"]
    return cp, probs


def chain_problems(s):
    """系列里有效的检查点连成一条链：每根棒一个、后一个的 previous_checkpoint_hash 等于前一个的 card_hash、
    链起点没有前驱、登记簿的 active_checkpoint 指着链尾。返回 (问题清单, 链上个数)。"""
    log = sorted((x for x in s.get("checkpoint_log", []) if x.get("status") == "active"), key=lambda x: x.get("seq", 0))
    probs, prev = [], None
    for e in log:
        cp, p = load_checkpoint(e.get("path", ""))
        probs += p
        if cp:
            if e.get("card_hash") != cp["card_hash"] or e.get("handoff_id") != cp["handoff_id"] or e.get("seq") != cp["checkpoint_seq"]:
                probs.append(f"【哈希不符】登记簿记的第 {e.get('seq')} 棒检查点与文件对不上")
            if prev is None:
                if cp["previous_checkpoint_hash"]:
                    probs.append("【序号不连续】链上第一个检查点带着前驱哈希，登记簿里却没有前一个")
            elif cp["checkpoint_seq"] != prev["checkpoint_seq"] + 1:
                probs.append(f"【序号不连续】第 {cp['checkpoint_seq']} 棒的检查点前面是第 {prev['checkpoint_seq']} 棒的，中间断了一根")
            elif cp["previous_checkpoint_hash"] != prev["card_hash"]:
                probs.append(f"【序号不连续】哈希链断了：第 {cp['checkpoint_seq']} 棒的 previous_checkpoint_hash 不等于前一个的 card_hash")
            prev = cp
    act = s.get("active_checkpoint") or {}
    if log and act.get("handoff_id") != log[-1].get("handoff_id"):
        probs.append("【序号不连续】登记簿的 active_checkpoint 不是链上最后一个检查点")
    return probs, len(log)


def run_tests(cmds, cwd):
    """跑检查点登记的验收测试（状态文件第 6 节）。破坏性命令不代跑、直接算失败（Eric 2026-11-30：破坏性的要问他）。
    返回 (问题清单, 通过数)。"""
    probs, passed, end = [], 0, time.time() + CP_TEST_TOTAL
    for cmd in cmds:
        if is_dangerous(cmd):
            probs.append(f"【验收测试失败】这条是破坏性命令，脚本不代跑，要问 Eric：{cmd}")
            continue
        if CTR_SLOT.search(cmd):
            # v2.5.2：上一棒留了没填的占位符。还是算失败（是风险信号），但明说原因和处理办法
            probs.append(f"【验收测试失败】这条带着没填的占位符，脚本没法代跑（上一棒写状态文件第 6 节时留下的）：{cmd[:160]}"
                         + ("…" if len(cmd) > 160 else "") + "。处理：按真实参数自己跑一遍这条，结果写进你的说明；没法跑的如实告诉用户")
            continue
        left = end - time.time()
        if left <= 0:
            probs.append(f"【验收测试失败】验收测试合计超过 {CP_TEST_TOTAL} 秒，这条没跑到：{cmd}")
            continue
        t = min(CP_TEST_TIMEOUT, left)
        try:
            p = subprocess.run(cmd, shell=True, executable="/bin/bash", cwd=cwd, capture_output=True, text=True, timeout=t)
        except subprocess.TimeoutExpired:
            probs.append(f"【验收测试失败】超过 {int(t)} 秒没跑完：{cmd}")
            continue
        if p.returncode != 0:
            tail = [x[:200] for x in (p.stdout + p.stderr).strip().splitlines()[-3:]]
            probs.append(f"【验收测试失败】退出码 {p.returncode}：{cmd}" + "".join("\n      " + x for x in tail)
                         + ("；这条里有尖括号括起来的词，像没填的占位符：是的话按真实参数自己跑一遍" if re.search(r"<[^<>\s]+>", cmd) else ""))
        else:
            passed += 1
    return probs, passed


def recover_problems(series_key, s, lg, ws):
    """恢复验收（R8 的 c）。返回 (问题清单, 概览)；问题里的【】是风险信号的种类。"""
    probs, n_chain = chain_problems(s)
    e = next((x for x in s.get("checkpoint_log", []) if x.get("status") == "active" and x.get("seq") == lg["n"]), None)
    if not e or e.get("handoff_id") != lg.get("handoff_id"):
        return probs + [f"【序号不连续】登记簿里第 {lg['n']} 棒没有对应的检查点（handoff_id {lg.get('handoff_id') or '空'}）"], ""
    if lg.get("checkpoint") and lg["checkpoint"] != e["path"]:
        probs.append(f"【哈希不符】登记簿里这根棒记的检查点路径与检查点清单里的不是同一个：{lg['checkpoint']} ≠ {e['path']}")
    cp, p = load_checkpoint(e["path"])
    probs += p
    if not cp:
        return probs, ""
    if cp["series_id"] != series_key or cp["to_leg"] != lg["n"] or cp["from_leg"] != lg["n"] - 1 or cp["checkpoint_seq"] != lg["n"]:
        probs.append(f"【序号不连续】检查点记的是系列 {cp['series_id']} 第 {cp['from_leg']} 棒交第 {cp['to_leg']} 棒，"
                     f"登记簿里这根是「{s['name']}」第 {lg['n']} 棒")
    refs = cp["user_request_refs"]
    tok = lg.get("bound_token") or lg.get("token") or cp["handoff_id"]
    fixed = f"运行 python3 ~/.zcode/hooks/handoff_card.py restore --token {tok} --workspace {ws} 从检查点恢复，再运行校验"
    card_path = os.path.join(ws, "HANDOFF.md")
    card_ok = os.path.isfile(card_path) and hashlib.sha256(
        card_core(open(card_path, encoding="utf8").read()).encode("utf8")).hexdigest() == refs["card"]["sha256_core"]
    if not card_ok:
        probs.append((f"【哈希不符】工作区里没有交接卡：{card_path}；" if not os.path.isfile(card_path)
                      else "【哈希不符】工作区的交接卡与检查点存的对不上（被改过，或被别的系列的卡覆盖）；") + fixed)
    if refs.get("appendix"):
        ap = os.path.join(ws, "HANDOFF.appendix.md")
        if not os.path.isfile(ap) or file_hash(ap) != refs["appendix"]["sha256"]:
            probs.append("【哈希不符】交接卡附录不见了，或与检查点存的对不上：" + ap + "；" + fixed)
    fm = refs.get("first_message") or {}
    if fm and (not os.path.isfile(fm["path"]) or file_hash(fm["path"]) != fm["sha256"]):
        probs.append("【引用不存在】接力首消息不见了或被改过：" + fm["path"] + "；" + fixed)
    n_done = n_all = 0
    for a in cp["completed"]:
        if a["kind"] == "missing":
            continue
        n_all += 1
        q = os.path.expanduser(a["artifact_path"].rstrip("/"))
        if not os.path.exists(q):
            probs.append(f"【产物变了】第 2 节列为已完成的{'目录' if a['kind'] == 'dir' else '文件'}不见了：{a['artifact_path']}")
        elif a["kind"] == "file" and a.get("hash") and file_hash(q) != a["hash"]:
            probs.append(f"【产物变了】已完成的产物内容变了：{a['artifact_path']}（relay 时 sha256 {a['hash'][:12]}…，现在不一样；"
                         "是本棒开工后自己改的就属正常，恢复验收只在开工时算数）")
        elif a["kind"] == "file" and not a.get("hash") and os.path.getsize(q) != a.get("size"):
            probs.append(f"【产物变了】已完成的产物大小变了：{a['artifact_path']}（relay 时 {a.get('size')} 字节）")
        else:
            n_done += 1
    n_ref, n_changed = 0, 0
    for r in cp["evidence_refs"]:
        if r["kind"] == "missing":
            continue
        q = os.path.expanduser(r["path"].rstrip("/"))
        if not os.path.exists(q):
            probs.append(f"【引用不存在】检查点引用的{'目录' if r['kind'] == 'dir' else '文件'}不见了：{r['path']}")
        else:
            n_ref += 1
            n_changed += int(bool(r.get("sha256")) and os.path.isfile(q) and file_hash(q) != r["sha256"])
    mode = s.get("mode") or ""
    if mode not in ("yolo", "build", "guarded"):
        probs.append(f"【权限无法证明】系列登记簿里这个系列现行的权限是「{mode or '空'}」，证明不了新棒的权限")
    elif cp["permission_state"].get("series_mode") == "yolo" and mode != "yolo":
        probs.append(f"【权限无法证明】检查点记的是 yolo，登记簿现在是 {mode}：系列权限只升不降")
    if not (cp["open_obligations"] or "").strip() or not (cp["next_action"] or "").strip():
        probs.append("【内部矛盾】检查点里没有未完成项或下一步")
    tprobs, n_pass = run_tests(cp["acceptance_tests"], ws)
    probs += tprobs
    summ = (f"检查点 cp-{cp['checkpoint_seq']:03d}-{cp['handoff_id'][:8]}｜哈希有效｜序号连续（链上 {n_chain} 个）｜"
            + ("卡片与检查点一致" if card_ok else "卡片与检查点不符")
            + f"｜产物 {n_done}/{n_all} 个相符｜引用 {n_ref} 个在" + (f"（内容已变 {n_changed} 个，不计）" if n_changed else "")
            + f"｜验收测试 {n_pass}/{len(cp['acceptance_tests'])} 通过｜权限取自系列登记簿：{mode or '空'}")
    # v2.5：契约这一块（卡片被改过时拿检查点存的原文核对，卡片本身的问题上面已经报了）
    cprobs, cinfo = ctr_check(s, cp, open(card_path, encoding="utf8").read() if card_ok else cp.get("card_text") or "")
    probs += cprobs
    if cinfo:
        summ += "｜契约 " + cinfo["brief"]
    return probs, summ


def recover_for_card(ws):
    """工作区这张卡是系列接力出来的、且接棒那一棒有检查点 → 走恢复验收；其余（旧卡片、检查点上线前交接的系列）返回 ([], "")。"""
    try:
        card = open(os.path.join(ws, "HANDOFF.md"), encoding="utf8").read()
    except OSError:
        return [], ""
    m = re.search(r"<!-- handoff-relay series=(\S+) .*? leg=(\d+) ", card)
    if not m:
        return [], ""
    key = m.group(1)
    s = load_reg(quiet=True)["series"].get(key)
    lg = next((x for x in (s or {}).get("legs", []) if x["n"] == int(m.group(2)) + 1), None)
    if not s or not lg or not lg.get("checkpoint"):
        return [], ""
    try:
        return recover_problems(key, s, lg, ws)
    except (OSError, KeyError, TypeError, ValueError) as ex:
        return [f"【哈希不符】恢复验收没跑完：{ex.__class__.__name__}: {ex}"], ""


def leg_by_token(reg, tok):
    """按令牌、承接后的令牌或 handoff_id（前 8 位起）找棒。返回 (系列ID, 系列, 棒) 或 None。"""
    for key, s in reg["series"].items():
        for lg in s["legs"]:
            if tok and (tok in (lg.get("token"), lg.get("bound_token"), lg.get("handoff_id"))
                        or (len(tok) >= 8 and (lg.get("handoff_id") or "").startswith(tok))):
                return key, s, lg
    return None


def restore_hint(sid, ws):
    """卡片不见时找找有没有检查点能恢复：sid 是出卡的旧棒（首消息里校验命令带的那个会话），它交出去的下一棒有检查点就给恢复命令。"""
    info = leg_info(load_reg(quiet=True), sid) if sid else None
    if not info:
        return ""
    s, lg = info
    nxt = next((x for x in s["legs"] if x["n"] == lg["n"] + 1 and x.get("checkpoint")), None)
    if not nxt:
        return ""
    cp, _probs = load_checkpoint(nxt["checkpoint"])
    if not cp:
        return ""
    return (f"检查点 cp-{nxt['n']:03d}-{cp['handoff_id'][:8]} 在、自哈希有效：运行 python3 ~/.zcode/hooks/handoff_card.py restore "
            f"--token {nxt.get('bound_token') or nxt.get('token') or cp['handoff_id']} --workspace {ws} 恢复卡片、附录和首消息，再运行校验")


def do_restore(args):
    """从检查点恢复工作区的交接材料（卡片、附录、首消息）。幂等：恢复多少次结果都一样；只认自哈希有效、
    登记簿里仍有效的检查点；工作区里原有的卡片和附录先挪进 .handoff-archive/，不删。"""
    reg = load_reg()
    hit = leg_by_token(reg, args.token)
    if not hit:
        raise SystemExit(f"登记簿里没有令牌 {args.token} 对应的棒")
    key, s, lg = hit
    if not lg.get("checkpoint"):
        raise SystemExit(f"「{s['name']}」第{lg['n']}棒是检查点上线前交接的，没有检查点可恢复：请由上一棒重新运行 relay")
    cp, probs = load_checkpoint(lg["checkpoint"])
    if probs or not cp:
        raise SystemExit("恢复不了：" + "；".join(probs))
    if not next((x for x in s.get("checkpoint_log", []) if x.get("status") == "active" and x.get("seq") == lg["n"]
                 and x.get("card_hash") == cp["card_hash"]), None):
        raise SystemExit(f"恢复不了：第{lg['n']}棒的检查点已作废，或与登记簿记的对不上（cp-{lg['n']:03d}-{cp['handoff_id'][:8]}），用 status 看系列现状")
    ws = os.path.abspath(args.workspace or lg.get("workspace") or s.get("workspace") or os.getcwd())
    tok = lg.get("bound_token") or lg.get("token") or cp["handoff_id"]
    text, old = cp["card_text"], ""
    card_path, app = os.path.join(ws, "HANDOFF.md"), os.path.join(ws, "HANDOFF.appendix.md")
    if os.path.isfile(card_path):
        old = open(card_path, encoding="utf8").read()
        if f"series={key} " in old and f"token={tok} " in old and "\n## 8. " in old:
            text = card_core(text) + old[old.rindex("\n## 8. "):]     # 同一次接力留下的卡：第 8 节里的裁决记录留着
    same = old == text and bool(cp.get("appendix_text")) == os.path.isfile(app) and (
        not cp.get("appendix_text") or open(app, encoding="utf8").read() == cp["appendix_text"])
    did = []
    if not same:
        os.makedirs(os.path.join(ws, ".handoff-archive"), exist_ok=True)
        tag = datetime.datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        for p in (card_path, app):
            if os.path.isfile(p):
                os.replace(p, os.path.join(ws, ".handoff-archive", os.path.basename(p)[:-3] + f".{tag}.md"))
        open(card_path, "w", encoding="utf8").write(text)
        did.append("交接卡")
        if cp.get("appendix_text"):
            open(app, "w", encoding="utf8").write(cp["appendix_text"])
            did.append("附录")
    fm = cp["user_request_refs"].get("first_message") or {}
    if fm and cp.get("first_message_text") and (not os.path.isfile(fm["path"]) or open(fm["path"], encoding="utf8").read() != cp["first_message_text"]):
        open(fm["path"], "w", encoding="utf8").write(cp["first_message_text"])
        did.append("首消息")
    print(("已从检查点恢复：" + "、".join(did) if did else "工作区里的交接材料已经与检查点一致，不用恢复")
          + f"｜检查点 cp-{lg['n']:03d}-{cp['handoff_id'][:8]}｜{ws}"
          + ("｜原有文件已挪进 " + os.path.join(ws, ".handoff-archive") if did else "")
          + f"\n接着运行：python3 ~/.zcode/hooks/handoff_card.py verify --session {cp['creator_session_id']} --workspace {ws}")


# ———— 人用的子命令 ————


# ———— v2.5 契约层：基线＋只追加的修订事件，脚本算出当前有效契约（设计见 接力自动化/work/DESIGN.md 第 5 节）————

ANCHOR_EVERY = 3        # 默认每 3 棒强制回锚一次（取 ScienceClaw 的建议值；它引的衰减数字没核实，只取做法）
CONTRACT_SOFT = 2400    # 卡片第 1、4、5 节的契约超过这么多 token 算「接近预算」（整张卡上限 8000）：下一次回锚把失效的条目撤销
MIN_QUOTE = 6           # 改语义的修订，引文去掉空白后至少这么长；太短的（「继续」）哪条原话里都有，不算来源
CTR_OPS = ("ADD", "AMEND", "REVOKE", "RESOLVE", "BASELINE_DEFECT", "NOCHANGE", "ANCHOR")
CTR_SEMANTIC = ("ADD", "AMEND", "REVOKE", "BASELINE_DEFECT")
CTR_STATUS_CN = {"active": "有效", "revoked": "已撤销", "resolved": "已决", "disputed": "有争议"}
CTR_WHY_OF = {"id": "条目编号", "text": "「正文：」", "quote": "「引文：」"}
CTR_ALLOWED_FROM = {   # v2.5.1：每种操作要求条目的现状。v2.5 里已决的条目什么都做不了、撤销的只能换编号，报错提示让走的路自己就堵死
    "AMEND": ("active", "disputed", "resolved", "revoked"),   # 改写，并且重新成为现行条目（撤销的、已决的都能这样拉回来）
    "REVOKE": ("active", "disputed", "resolved"),
    "BASELINE_DEFECT": ("active",),
}
CTR_FIX_OF = {   # 条目的现状不合要求时，提示走得通的路
    "revoked": "撤销了的条目不再有效；要把它重新写成现行条目用 AMEND（带引文）",
    "resolved": "已决的未决问题：结论错了用 REVOKE 撤销，或 AMEND 改写（都带引文）",
    "disputed": "有争议的条目已经记过底本缺陷：证据明确的用 AMEND 改掉，失效的用 REVOKE 撤销",
}
CTR_EVENT_HEAD = re.compile(r"(?m)^ *#{1,6} *[A-Za-z]*[0-9]+ +(?:ADD|AMEND|REVOKE|RESOLVE|BASELINE_DEFECT|NOCHANGE|ANCHOR)(?![A-Za-z_])[^\n]*")
CTR_HELPER_5 = "决定｜系列权限由"     # 卡片第 5 节末尾「决定｜系列权限由 build 升为 yolo…」那一行：generate_card 按系列权限升级加的，不是契约条目
CTR_PLACEHOLDER = re.compile(r"^[（(]\s*(?:无(?![^\s）).。、，,；;：:])|待填)")   # 占位行「（无）」「（待填…）」：不进基线，照抄时放行
CTR_HAN = re.compile(r"[\u4e00-\u9fff]")   # 汉字。自动认领两边都只留汉字：空白、数字、字母、标点不参与
CTR_SLOT = re.compile(r"<[^<>]*[\u4e00-\u9fff][^<>]*>|<[A-Za-z][A-Za-z0-9]*_[A-Za-z0-9_]*>")   # 状态文件第 6 节里没填的占位符：<拷贝目录>、< 拷贝目录 >、<旧会话ID>、<copy_dir>（带下划线的英文名；没有下划线的分不清是不是重定向，不拦）；verify 没法代跑
CTR_DOC_PREFIX = re.compile(r"^([^：\n]{1,40})：")   # v2.5.5：散文前缀「MacBook 真测：」这类；前缀里带引号的（echo "错误：x"、ssh … '测试：…'）不算
def doc_lines(items):
    """第 6 节里像文档行而不是裸命令的行（v2.5.5）：带反引号、带「→」、或冒号前是带汉字的散文前缀。
    verify 把整行喂给 bash：反引号成命令替换、说明文字成命令名，退出码恒 127（第 4、7 棒两度实际发生）。"""
    out = []
    for ln in items:
        if "`" in ln or "→" in ln:
            out.append(ln)
            continue
        m = CTR_DOC_PREFIX.match(ln)
        if m and CTR_HAN.search(m.group(1)) and not re.search(r"['\"`]", m.group(1)):
            out.append(ln)
    return out
def ctr_hash(obj):
    return hashlib.sha256(json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf8")).hexdigest()


def ctr_norm(text):
    """引文核对和「照抄」比对用：去掉全部空白，其余一字不差（汉字之间有没有空白看不出，也不改意思）。"""
    return re.sub(r"\s+", "", text or "")


def ctr_id(text):
    """一行开头的条目编号（G1、N2、T3、C4、D5、Q6）→ (类别, 数字, 正文)；没有编号就 None。"""
    m = re.match(r"^([GNCTDQ])(\d+)(?:[.、．:：\s]+(.*))?$", text.strip())
    return (m.group(1), int(m.group(2)), (m.group(3) or "").strip()) if m else None


def ctr_lines(text):
    """一节里按条列出的行（去掉「- 」「1. 」这类记号）；小标题不算。"""
    return [x for x in cp_items(text) if not x.startswith("#")]


def ctr_sec9_span(text):
    """第 9 节正文在状态文件里的 (起, 止)；没有这一节是 None。标题带编号 9、或者以「契约修订」开头（「## 契约修订」「## 九、契约修订」）都认
    （v2.5.1：v2.5 只认编号，写成「## 契约修订」时整节的修订静默不生效）。正文到下一个一、二级标题为止。"""
    m = (re.search(r"(?m)^#{2,3} *9(?![0-9])[^\n]*$", text or "")
         or re.search(r"(?m)^#{2,3} *(?:[0-9一二三四五六七八九十]+[.、．:：)）] *)?契约修订[^\n]*$", text or ""))
    if not m:
        return None
    nxt = re.search(r"(?m)^#{1,2} ", text[m.end():])
    return (m.end(), m.end() + nxt.start()) if nxt else (m.end(), len(text))


def ctr_sec9(text):
    """状态文件第 9 节「契约修订」的正文；没有这一节就是空串。"""
    sp = ctr_sec9_span(text)
    return text[sp[0]:sp[1]] if sp else ""


def ctr_stray_events(text):
    """状态文件里不在第 9 节下面的修订事件标题：第 9 节的标题认不出、事件写进了别的节、新事件追加到了别的节后面。
    v2.5 这时整段静默不生效、relay 照常成功——写的人以为改了契约，其实没有（v2.5.1 当场报错）。"""
    if not text:
        return []
    sp = ctr_sec9_span(text)
    outside = text[:sp[0]] + "\n" + text[sp[1]:] if sp else text
    return [x.strip() for x in CTR_EVENT_HEAD.findall(outside)]

def ctr_parse_events(text):
    """状态文件第 9 节「契约修订」里的事件：每条一个三级标题「### E1 AMEND D2」，下面「引文：」「正文：」这类字段一行一个。
    认不出的标题、字段以外的文字都直接报错——不许悄悄跳过（跳过了，写的人以为改了契约，其实没有）。"""
    cur, out = None, []
    for t in ctr_sec9(text).splitlines():
        t = t.strip()
        if not t:
            continue
        h = re.match(r"^#{3,6} *([A-Za-z]*[0-9]+) +([A-Za-z_]+)(?: +([A-Za-z][0-9]+))?(?: +.*)?$", t)
        if t.startswith("#"):
            if not h:
                raise SystemExit(f"状态文件第 9 节的事件标题认不出：『{t[:60]}』。写成「### E3 AMEND D2」这样：事件编号、操作、条目编号")
            cur = {"key": h.group(1).upper(), "op": h.group(2).upper(), "id": (h.group(3) or "").upper(), "fields": {}}
            out.append(cur)
            continue
        f = re.match(r"^(?:[-*•] *)?(引文|正文|依据|理由|证据|覆盖|说明)[:：](.*)$", t)
        if not f or not cur:
            raise SystemExit(f"状态文件第 9 节有一行认不出（事件 {cur['key'] if cur else '（前面还没有事件标题）'}）：『{t[:60]}』。"
                             "字段只有：引文、正文、依据、理由、证据、覆盖、说明，一个字段一行")
        if f.group(1) in cur["fields"]:
            raise SystemExit(f"状态文件第 9 节的事件 {cur['key']} 里「{f.group(1)}」写了两遍")
        cur["fields"][f.group(1)] = f.group(2).strip()
    return out


def ctr_effective(contract):
    """当前有效契约＝基线＋按顺序施加的修订事件。纯函数：同样的输入永远得到同样的输出，模型不自己合并修订。"""
    atoms = {}

    def fresh(i, kind, text, refs, auto=None):
        atom = {"id": i, "kind": kind, "text": text, "status": "active", "refs": list(refs), "via": [],
                "resolution": "", "evidence": None, "defect": "", "revoked_by": ""}
        if auto:
            atom["auto"] = list(auto)     # v2.5.2：建基线时按字面认领（最长公共子串）的来源，开工对照里标出来；老基线没有这个键，已有契约的哈希不变
        return atom

    for a in contract["baseline"]:
        atoms[a["id"]] = fresh(a["id"], a["kind"], a["text"], a.get("refs") or [], a.get("auto"))
    for ev in contract["events"]:
        a = atoms.get(ev.get("id") or "")
        if ev["op"] == "ADD":
            a = atoms[ev["id"]] = fresh(ev["id"], ev["id"][0], ev["text"], [])
        elif ev["op"] == "RESOLVE":
            a["status"], a["resolution"], a["evidence"] = "resolved", ev["text"], ev.get("evidence")
            a["via"].append(ev["key"])
            continue
        elif ev["op"] == "REVOKE":
            a["status"], a["revoked_by"] = "revoked", ev["key"]
            a["via"].append(ev["key"])
            continue
        elif ev["op"] in ("NOCHANGE", "ANCHOR"):
            continue
        elif ev["op"] == "BASELINE_DEFECT":
            a["status"], a["defect"] = "disputed", ev["key"]
        elif ev["op"] == "AMEND":
            # v2.5.1：AMEND 是把这条重新写成现行条目——撤销的、已决的也能这样拉回来，原来记的撤销事件、结论、证据、缺陷一并清掉
            a["text"], a["status"], a["defect"] = ev["text"], "active", ""
            a["revoked_by"], a["resolution"], a["evidence"] = "", "", None
        a["refs"] = sorted(set(a["refs"]) | set(ev.get("refs") or []))
        a["via"].append(ev["key"])
    return atoms


def ctr_render(atoms, unsourced=()):
    """卡片第 1、4、5 节的正文：条目按类别排好、一条一行、编号在前。文字逐字取自契约，这里不改写。
    撤销的条目不列在现行条目里，只在末尾留一行编号（来龙去脉在修订事件里，不删）。"""
    def order(x):
        return (x["kind"], int(x["id"][1:]))

    def lines(kinds):
        out = []
        for a in sorted((x for x in atoms.values() if x["kind"] in kinds), key=order):
            if a["status"] == "revoked":
                continue
            if a["status"] == "disputed":
                tail = f" 〔有争议：{a['defect']} 记了底本缺陷、和原话对不上，以第 0 节为准〕"
            elif a["status"] == "resolved":
                tail = f" → 已决：{a['resolution']}"
            else:
                tail = ""
            out.append(f"- {a['id']} {a['text']}{tail}")
        gone = [f"{a['id']}（{a['revoked_by']}）" for a in sorted(atoms.values(), key=order)
                if a["status"] == "revoked" and a["kind"] in kinds]
        if gone:
            out.append("- 已撤销、不再有效（别当成现行契约；来龙去脉在修订事件里）：" + "、".join(gone))
        return "\n".join(out) or "（无）"

    sec5 = lines(("D",))
    if unsourced:
        sec5 += ("\n⚠ 无来源的修改（引不上 Eric 原话，没有生效；新棒按第 7 节升级，由旧棒裁决——补上原话，或撤销这条修改）：\n"
                 + "\n".join(f"- {u['key']} {u['op']} {u['id']}：{(u.get('text') or u.get('note') or '')[:80]}"
                             + (f"｜引文「{u['quote'][:60]}」" if u.get("quote") else "｜没写引文")
                             + (f"｜{u['why']}" if u.get("why") else "") for u in unsourced))
    return {1: lines(("G", "N", "Q")), 4: lines(("T", "C")), 5: sec5}


def ctr_preview(body):
    """报错里引用一行：不超过 56 字照引；更长的给前 40 字和末尾 14 字（多写的尾巴常在末尾，只给开头看不出是哪里不对）。"""
    return body if len(body) <= 56 else body[:40] + "……" + body[-14:]


def ctr_allowed(atoms):
    """状态文件第 1、4、5 节里可以照抄的行（去空白后的正文，按节分）：卡片照契约渲染出来的每一行——含有争议、已决的尾注和末尾「已撤销」那一行——
    加上条目不带尾注的正文。都从 ctr_render 来，所以照抄卡片必过（v2.5.1；v2.5 拿条目正文比开头，照抄带「已撤销」那一行的卡片被拒）。"""
    secs, out = ctr_render(atoms), {}
    for k, kinds in ((1, "GNQ"), (4, "TC"), (5, "D")):
        ok = set()
        for ln in ctr_lines(secs[k]):
            p = ctr_id(ln)
            ok.add(ctr_norm(p[2] if p else ln))
        ok |= {ctr_norm(a["text"]) for a in atoms.values() if a["kind"] in kinds and a["status"] != "revoked"}
        out[k] = ok
    return out


def ctr_extra(got, allowed):
    """状态文件第 1、4、5 节里照抄不了的行（契约里没有的：新加的、条目后面多写尾巴的）。占位行、第 5 节末尾的权限行放行。"""
    extra = []
    for k in (1, 4, 5):
        for ln in ctr_lines((got or {}).get(k, "")):
            p = ctr_id(ln)
            body = p[2] if p else ln
            nb = ctr_norm(body)
            if nb not in allowed[k] and not CTR_PLACEHOLDER.match(body) and not (k == 5 and nb.startswith(CTR_HELPER_5)):
                extra.append(f"第 {k} 节「{ctr_preview(body)}」")
    return extra


def ctr_han(text):
    """只留汉字（自动认领用）：空白、数字、字母、标点都去掉。日期、版本号、英文名碰巧相同不算来源；全角半角标点、字间空白有差别也不影响。"""
    return "".join(CTR_HAN.findall(text or ""))


def ctr_auto_refs(text, msgs):
    """建基线时自动认领来源（v2.5.2；Eric 2026-12-05：「建契约基线时要不要按原子子串自动认领条目来源？」→「要」）：
    条目正文和每条原话都只留汉字，最长公共子串不少于 MIN_QUOTE 个汉字，就把那条原话的编号认作来源。转述的认不出来（已知局限，如实写）。"""
    a, out = ctr_han(text), []
    for k, m in enumerate(msgs, 1):
        b = ctr_han(m.get("text", ""))
        hit = difflib.SequenceMatcher(None, a, b, autojunk=False).find_longest_match(0, len(a), 0, len(b))
        if hit.size >= MIN_QUOTE:
            out.append(k)
    return out


def ctr_basis(a):
    """开工对照、relay 输出里每条契约后面的「｜依据 #n」（v2.5.2）：取条目的来源编号；建基线时按字面认领的（最长公共子串，可能碰巧字相同）
    标「（按字面认领）」；正文里已经写了「依据 #n」的不重复印；没有来源的什么都不印。"""
    if not a.get("refs") or re.search(r"依据\s*[:：]?\s*#\s*\d", a.get("text", "")):
        return ""
    auto = set(a.get("auto") or [])
    return "｜依据 " + " ".join("#" + str(k) + ("（按字面认领）" if k in auto else "") for k in sorted(a["refs"]))


def ctr_why(anchored_leg, n, eff, secs):
    """第 n 棒交棒前该不该强制回锚：每 3 棒一次；契约和原话有冲突、契约接近预算时提前。返回原因列表（空＝不用）。
    「有原话没被契约覆盖」不在这里算：它只提醒，强制回锚那一次才要求清零。验收测试失败本身就是风险信号，不重复算。"""
    why = []
    if n - anchored_leg >= ANCHOR_EVERY:
        why.append(f"距上次回锚已 {n - anchored_leg} 棒（每 {ANCHOR_EVERY} 棒一次）")
    if any(a["status"] == "disputed" for a in eff.values()):
        why.append("契约和原话有冲突（记了 BASELINE_DEFECT）")
    tok = est_tokens("\n".join(secs.values()))
    if tok > CONTRACT_SOFT:
        why.append(f"契约约 {tok} token，接近预算 {CONTRACT_SOFT}（失效的条目用 REVOKE 撤销，带原话引文）")
    return why


def ctr_next_key(events):
    nums = [int(m.group(1)) for e in events for m in [re.search(r"([0-9]+)", e.get("key", ""))] if m]
    return max(nums, default=0) + 1


def ctr_apply(s, n, got, state_text, msgs):
    """relay 时整理契约（在登记簿的锁里调用；改的是 s["contract"]，登记簿存盘时才落盘，中途报错不作数）：
    没有契约 → 用状态文件的第 1、4、5 节建基线；有契约 → 第 1、4、5 节只许照抄，变化只来自第 9 节的修订事件。
    返回给卡片和检查点用的 dict。写错了（认不出、孤儿修订、状态转换不合法、写了契约里没有的行、引不上原话、该回锚没做）直接报错、不登记。"""
    stray = ctr_stray_events(state_text)
    if stray:
        raise SystemExit(
            "状态文件里有修订事件的标题不在第 9 节里，没有生效，本次未登记：" + "；".join(f"『{x[:40]}』" for x in stray[:5])
            + (f"（共 {len(stray)} 处）" if len(stray) > 1 else "")
            + "。修订事件要写在二级标题「## 9. 契约修订」下面（标题带编号 9，或以「契约修订」开头），挪进去以后重新运行 relay；"
            "只是在举例、引用写法的，别写成以 # 开头的行")
    extra = []
    c = s.get("contract")
    if not c:
        lack = [k for k in (1, 4, 5) if not (got or {}).get(k, "").strip()]
        if lack:
            raise SystemExit("这是本系列第一次接力、还没有契约基线：状态文件里认不出第 " + "、".join(map(str, lack)) +
                             " 节（每节一个二级标题，如「## 1. 任务目标与总结构」）。这三节就是契约基线，一条一行，不能少")
        base, used, fillers, claimed = [], set(), [], []
        for k, kind in ((1, "G"), (4, "T"), (5, "D")):
            for ln in ctr_lines(got[k]):
                if CTR_PLACEHOLDER.match(ln):      # v2.5.1：「（无）」「（待填…）」是占位，不是条目（v2.5 把它建成了永久条目）
                    fillers.append(f"第 {k} 节「{ln[:20]}」")
                    continue
                p = ctr_id(ln)
                kid, num, text = (p[0], p[1], p[2]) if p else (kind, 1, ln)
                if not text:
                    raise SystemExit(f"状态文件第 {k} 节有一行只有编号没有正文：『{ln[:40]}』")
                while f"{kid}{num}" in used:
                    num += 1
                used.add(f"{kid}{num}")
                # v2.5.2：正文里写了「依据 #n」的照旧算来源；没写的按原话子串自动认领（Eric 2026-12-05 定「要」）。不改条目文字
                own = {int(x) for x in re.findall(r"#(\d+)", text)}
                auto = [k for k in ctr_auto_refs(text, msgs) if k not in own]
                claimed += [(f"{kid}{num}", k) for k in auto]
                base.append({"id": f"{kid}{num}", "kind": kid, "text": text, "refs": sorted(own | set(auto)), "auto": auto})
        c = s["contract"] = {"schema": 1, "created": now(), "created_leg": n, "baseline": base, "events": [],
                             "unsourced": [], "unsourced_history": [], "anchored_leg": n, "anchored_upto": len(msgs)}
        note = (f"契约基线已建（第 {n} 棒，来自状态文件的第 1、4、5 节" + ("；跳过占位行：" + "、".join(fillers) if fillers else "")
                + f"；自动认领来源 {len(claimed)} 条（涉及 {len({i for i, _ in claimed})} 条条目））")
    else:
        allowed = ctr_allowed(ctr_effective(c))     # 上一张卡的样子（照抄的人手里那份）；本棒修订之后的样子等事件施加完再比，见下
        extra = ctr_extra(got, allowed)
        note = ""    # 上一棒留下的无来源记录归档（那一棒的事到它交棒为止）；本棒自己前一次 relay 记下的留着，重跑时好比对
    c["unsourced_history"] = c.get("unsourced_history", []) + [u for u in c["unsourced"] if u.get("leg") != n]
    c["unsourced"] = [u for u in c["unsourced"] if u.get("leg") == n]
    done = {e["key"]: e for e in c["events"]}
    pend = {u["key"]: u for u in c["unsourced"]}
    applied = skipped = 0
    refreshed = []      # v2.5.6：本次按引文重新定位过的已登记事件（进快照，relay 打给旧棒看）
    for raw in ctr_parse_events(state_text):
        key, op, f = raw["key"], raw["op"], raw["fields"]
        if op not in CTR_OPS:
            raise SystemExit(f"状态文件第 9 节的事件 {key}：操作「{op}」不认识，只能是 " + "、".join(CTR_OPS))
        rec = {"key": key, "op": op, "id": raw["id"], "text": f.get("正文", ""), "quote": f.get("引文", ""),
               "note": f.get("理由") or f.get("说明") or "", "refs": [], "evidence": None, "leg": n, "at": now()}
        for fld, need in (("id", op not in ("NOCHANGE", "ANCHOR")), ("text", op in CTR_SEMANTIC + ("RESOLVE",)),
                          ("quote", op in CTR_SEMANTIC)):
            if need and not rec[fld]:
                raise SystemExit(f"状态文件第 9 节的事件 {key} {op}：少了{CTR_WHY_OF[fld]}")
        if rec["id"] and not re.fullmatch(r"[GNCTDQ]\d+", rec["id"]):
            raise SystemExit(f"状态文件第 9 节的事件 {key} {op}：条目编号要是 G1、N2、T3、C4、D5、Q6 这样（类别字母＋数字），现在是「{rec['id']}」")
        given = sorted({int(x) for x in re.findall(r"#(\d+)", f.get("依据", "") + " " + f.get("覆盖", ""))})
        if op == "NOCHANGE" and not given:
            raise SystemExit(f"状态文件第 9 节的事件 {key} NOCHANGE：要用「覆盖：#4 #5」列出不改变契约的原话编号")
        bad = [k for k in given if not 1 <= k <= len(msgs)]
        if bad:
            raise SystemExit(f"状态文件第 9 节的事件 {key}：引用了不存在的原话编号 " + " ".join("#" + str(k) for k in bad)
                             + f"（第 0 节现在共 {len(msgs)} 条）")
        if rec["quote"]:
            q = ctr_norm(rec["quote"])
            rec["refs"] = [k for k in (given or range(1, len(msgs) + 1)) if q and q in ctr_norm(msgs[k - 1]["text"])]
        else:
            rec["refs"] = given
        if f.get("证据"):
            p = os.path.expanduser(f["证据"].strip())
            if not os.path.isfile(p):
                raise SystemExit(f"状态文件第 9 节的事件 {key}：证据文件不存在：{p}（RESOLVE 可以引产物，路径要写全）")
            rec["evidence"] = {"path": f["证据"].strip(), "sha256": file_hash(p)}
        sig_keys = ("op", "id", "text", "quote", "refs", "evidence", "note")
        sig = ctr_hash({k: rec[k] for k in sig_keys})
        old = done.get(key) or pend.get(key)
        if old:
            same = ctr_hash({k: old.get(k) for k in sig_keys}) == sig
            if not same and key in done and old.get("op") == op and old.get("id") == rec["id"] \
                    and ctr_hash([old.get(k) for k in ("text", "quote", "evidence", "note")]) == ctr_hash([rec[k] for k in ("text", "quote", "evidence", "note")]):
                # v2.5.6：除来源编号外内容全同＝同一件事。链里插进新原话（老会话的迟到消息、漏网的系统文本）会把编号整体推移，
                # 已登记事件的 refs 随之过期：按引文在当前链重新定位并就地刷新（引文是来源凭据，编号只是位置指针）。
                # 引文一条都对不上＝真变了，不算重新定位成功，落到下面的「已经记过」拦下（v2.5.2 的旧 leniency 引文没了也放行，这里收紧）
                reanch = sorted({k for k in range(1, len(msgs) + 1)
                                 if rec["quote"] and ctr_norm(rec["quote"]) in ctr_norm(msgs[k - 1]["text"])})
                if reanch:
                    if reanch != sorted(old.get("refs") or []):
                        old["refs"] = reanch
                        refreshed.append(f"{key} " + " ".join("#" + str(k) for k in reanch))
                    same = True     # v2.5.2：旧版本记下的事件被原样带着，只是引文出现的位置变了：还是同一件事，不算改过
            if same:
                skipped += 1          # 之前已经记过一模一样的（新一棒把上一棒的第 9 节原样带着）：不重复记
                continue
            if key in done:
                raise SystemExit(f"状态文件第 9 节的事件 {key} 已经记过、内容还不一样：修订只追加，已有事件不能改；要再改就换一个新编号")
            c["unsourced"].remove(pend.pop(key))     # 上一次没生效、这次改了引文：按新的重判
        if op in CTR_SEMANTIC and not re.findall(r"#(\d+)", f.get("依据", "")):
            # v2.5.2：Eric 2026-12-05「强制写依据的原话编号」。放在「之前已经记下一模一样的就跳过」后面——旧版本记下的事件原样带着时不受影响
            raise SystemExit(f"状态文件第 9 节的事件 {key} {op}：改语义的修订必须写「依据：#n」——n 是第 0 节原话的编号（现在 #1～#{len(msgs)}），"
                             "可以写几个（依据：#12 #26）；「引文：」必须出自这几条原话。写法（字段一行一个）：\n"
                             f"### {key} {op} {rec['id'] or '条目编号'}\n引文：……\n依据：#原话编号\n正文：……\n改完重新运行 relay")
        why = ""
        if op in CTR_SEMANTIC:
            if len(ctr_norm(rec["quote"])) < MIN_QUOTE:
                why = f"引文去掉空白不到 {MIN_QUOTE} 个字"
            elif not rec["refs"]:
                listed = " ".join("#" + str(k) for k in given)
                elsewhere = [k for k in range(1, len(msgs) + 1) if q in ctr_norm(msgs[k - 1]["text"])]
                why = (f"引文在「依据：{listed}」列的原话里找不到；这段引文出自 " + " ".join("#" + str(k) for k in elsewhere)
                       + "——把「依据：」改成它") if elsewhere else \
                    f"引文在「依据：{listed}」列的原话里找不到，哪条原话里都没有（要去空白后的精确子串，不能转述）"
        elif op == "RESOLVE" and not rec["refs"] and not rec["evidence"]:
            why = "既没有引得上原话的引文，也没有证据文件"
        if why:
            rec["why"] = why
            c["unsourced"].append(rec)
            pend[key] = rec
            continue
        a = ctr_effective(c).get(rec["id"])
        if op == "ADD":
            if a:
                raise SystemExit(f"状态文件第 9 节的事件 {key} ADD {rec['id']}：这个编号已经有了（现在{CTR_STATUS_CN[a['status']]}）；"
                                 + ("新条目换一个没用的编号；要恢复这条内容用 AMEND（带引文）重写" if a["status"] == "revoked"
                                    else "新条目换一个没用的编号，改旧条目用 AMEND"))
        elif op in ("AMEND", "REVOKE", "BASELINE_DEFECT"):
            if not a:
                raise SystemExit(f"状态文件第 9 节的事件 {key} {op} {rec['id']}：契约里没有这个条目编号（孤儿修订）。现有的："
                                 + " ".join(sorted(a_["id"] for a_ in ctr_effective(c).values())))
            if a["status"] not in CTR_ALLOWED_FROM[op]:
                raise SystemExit(f"状态文件第 9 节的事件 {key} {op} {rec['id']}：这条现在是{CTR_STATUS_CN[a['status']]}，不能 {op}；"
                                 + CTR_FIX_OF[a["status"]])
        elif op == "RESOLVE":
            if not a or a["kind"] != "Q":
                raise SystemExit(f"状态文件第 9 节的事件 {key} RESOLVE {rec['id']}：RESOLVE 只用于未决问题（Q 开头的编号）")
            if a["status"] != "active":
                raise SystemExit(f"状态文件第 9 节的事件 {key} RESOLVE {rec['id']}：这条未决问题已经{CTR_STATUS_CN[a['status']]}"
                                 + ("；要恢复成未决用 AMEND 改写（带引文）" if a["status"] == "revoked"
                                    else "；要重问先 AMEND 改回未决（带引文），再 RESOLVE"))
        elif op == "ANCHOR":
            c["anchored_leg"], c["anchored_upto"] = n, len(msgs)
        c["events"].append(rec)
        done[key] = rec
        applied += 1
    # v2.5.6：本棒没把旧事件再写进第 9 节时，已登记事件里过期的来源编号也要在这里刷新（检查点每棒都快照，
    # 不刷新旧编号就永远留在检查点里、verify 每棒都报漂移注记）。只动「引文在当前链里找得到」的事件；找不到的不动（verify 照旧报错）
    for _ev in c["events"]:
        _qt = ctr_norm(_ev.get("quote") or "")
        if not _qt or not (_ev.get("refs") or []):
            continue
        if not [k for k in _ev["refs"] if not 1 <= k <= len(msgs) or _qt not in ctr_norm(msgs[k - 1]["text"])]:
            continue
        _reanch = sorted({k for k in range(1, len(msgs) + 1) if _qt in ctr_norm(msgs[k - 1]["text"])})
        if _reanch:
            _ev["refs"] = _reanch
            refreshed.append(f"{_ev['key']} " + " ".join("#" + str(k) for k in _reanch))
    eff = ctr_effective(c)
    secs = ctr_render(eff, c["unsourced"])
    if extra:
        # v2.5.1：本棒的修订施行之后再看一遍——照抄的人可能已经照第 9 节的新修订把行改好了，修订后的样子也算照抄
        extra = ctr_extra(got, ctr_allowed(eff))
    covered = set()
    for a in eff.values():
        covered |= set(a["refs"])
    for ev in c["events"]:
        covered |= set(ev.get("refs") or [])
    unc = [k for k in range(1, len(msgs) + 1) if k not in covered]
    if c["unsourced"]:
        raise SystemExit(
            "无来源修改：状态文件第 9 节有 " + str(len(c["unsourced"])) + " 条修订引不上 Eric 原话，没有生效，本次未登记"
            "（带着它登记，新棒一开工就得 FAIL、升级一轮才处理，不如现在改）：\n"
            + "".join(f"  - {u['key']} {u['op']} {u['id']}：{u['why']}｜引文「{u['quote'][:40]}」｜正文「{u['text'][:40]}」\n" for u in c["unsourced"])
            + "改法（三选一）：① 把「引文：」换成第 0 节某条原话的精确子串（可以去空白，不能转述），「依据：#n」写这条原话的编号；② 不改契约的，删掉这条事件；"
            "③ 定不了的，写进第 3 节当待 Eric 确认的事项。改完重新运行 relay")
    if extra:
        raise SystemExit(
            "这个系列已有契约基线（第 " + str(c.get("created_leg")) + " 棒建）：第 1、4、5 节是契约，由脚本生成，状态文件里至多照抄、不再从这里进卡片。"
            "状态文件里有 " + str(len(extra)) + " 行不在契约里：" + "；".join(extra) + "。\n"
            "（照抄的行要和卡片上的那一行一字不差，空白随便；条目后面多写的尾巴不算照抄，契约条目改一个字都要走第 9 节）\n"
            "要写进契约 → 挪到第 9 节「契约修订」写成事件（### E编号 ADD 条目编号，带「引文：」Eric 原话的精确子串和「依据：#n」原话编号）；"
            "只是进度或备注 → 挪到第 2、3 节；照抄的行删掉。改完重新运行 relay")
    if c.get("anchor_due") == n and (c["anchored_leg"] != n or unc):
        raise SystemExit(
            f"回锚没做完，本次未登记（第 {n} 棒交棒前必须回锚：上一棒交棒时就定下了）。"
            + ("" if c["anchored_leg"] == n else "状态文件第 9 节没有 ANCHOR 事件；")
            + (f"第 0 节还有 {len(unc)} 条原话没被契约覆盖："
               + " ".join(f"#{k}「{msgs[k - 1]['text'].strip()[:24]}」" for k in unc) if unc else "")
            + "\n做法：拿第 0 节全部原话逐条对一遍契约，在第 9 节追加事件——① 原话里有、契约里没有的 → ADD；"
            "② 条目和原话冲突 → BASELINE_DEFECT，证据明确的再 AMEND；③ 已失效的 → REVOKE（①②③都带「引文：」原话精确子串和「依据：#n」原话编号）；"
            "④ 问进度、催促、不改契约的 → NOCHANGE（覆盖：#4 #5）；⑤ 最后追加一条 ANCHOR。改完重新运行 relay")
    why = ctr_why(c["anchored_leg"], n + 1, eff, secs)
    if why:
        c["anchor_due"] = n + 1
    else:
        c.pop("anchor_due", None)
    return {"secs": secs, "note": note, "applied": applied, "skipped": skipped, "uncovered": unc,
            "snapshot": {"baseline": c["baseline"], "events": list(c["events"]), "unsourced": list(c["unsourced"]),
                         "baseline_hash": ctr_hash(c["baseline"]), "events_hash": ctr_hash(c["events"]),
                         "effective_hash": ctr_hash(eff), "created_leg": c["created_leg"],
                         "anchored_leg": c["anchored_leg"], "anchored_upto": c["anchored_upto"],
                         "note": note, "applied": applied, "skipped": skipped, "refreshed": refreshed,
                         "uncovered": unc, "anchor_why": why, "anchor_due": c.get("anchor_due"),
                         "events_text": ctr_sec9(state_text)}}


def ctr_check(s, cp, card):
    """恢复验收里契约这一块：登记簿里的基线＝检查点记的（基线不可变）、修订只追加、每条修订的引文在数据库原话里还找得到、
    卡片第 1、4、5 节＝契约渲染出来的样子；检查点里记着没生效的无来源修改也是风险信号。返回 (问题清单, 概览 或 None)。"""
    snap = cp.get("contract")
    if not snap:
        return [], None
    if not s.get("contract"):
        return ["【内部矛盾】检查点带着契约，登记簿里这个系列却没有契约"], None
    c, probs = s["contract"], []
    if ctr_hash(c.get("baseline")) != snap["baseline_hash"]:
        probs.append("【哈希不符】登记簿里的契约基线和检查点记的不一样（基线不可变，契约只能靠修订事件变化）")
    ce, pe = c.get("events") or [], snap["events"]
    changed = []
    if len(ce) < len(pe) or ctr_hash(ce[:len(pe)]) != snap["events_hash"]:
        probs.append("【哈希不符】契约修订记录不是只追加：检查点之后的记录被改过或删过")
    con = open_db()
    msgs = card_messages(con, cp["creator_session_id"], cp.get("card_text") or "")
    drift = []
    for ev in pe:
        q = ctr_norm(ev.get("quote"))
        bad = [k for k in (ev.get("refs") or [])
               if not 1 <= k <= len(msgs) or (q and q not in ctr_norm(msgs[k - 1]["text"]))]
        if bad and q:
            # v2.5.6：链里插进新原话会把编号整体推移，检查点（不可变）里的来源编号随之过期；引文在当前链里还找得到＝来源还在，
            # 只记漂移注记、不算问题（编号刷新发生在下一次 relay；引文一条都对不上才照旧报【无来源修改】）
            reanch = [k for k in range(1, len(msgs) + 1) if q in ctr_norm(msgs[k - 1]["text"])]
            if reanch:
                drift.append(f"{ev['key']} " + " ".join("#" + str(k) for k in (ev.get("refs") or []))
                             + "→" + " ".join("#" + str(k) for k in reanch))
                continue
        if bad:
            probs.append(f"【无来源修改】修订 {ev['key']}（{ev['op']} {ev.get('id', '')}）引的第 {bad[0]} 条原话里找不到它的引文"
                         "（数据库里现在是别的文字，或原话条数变了；引文在现在的第 0 节里一条都对不上）：旧会话重新运行 relay")
        if ev["op"] == "RESOLVE" and ev.get("evidence"):
            p = os.path.expanduser(ev["evidence"]["path"])
            if not os.path.isfile(p):
                probs.append(f"【引用不存在】修订 {ev['key']}（RESOLVE）引的证据文件不见了：{ev['evidence']['path']}")
            elif ev["evidence"].get("sha256") and file_hash(p) != ev["evidence"]["sha256"]:
                changed.append(ev["key"])     # v2.5.1：relay 时记的 sha256 真比了；只报不拦（证据常是往后还会写的文档，拦了以后每根棒开工都要升级）
    if snap["unsourced"]:
        probs.append("【无来源修改】有 " + str(len(snap["unsourced"])) + " 条契约修订引不上 Eric 原话、没有生效："
                     + "；".join(f"{u['key']} {u['op']} {u['id']}（{u.get('why', '')}）" for u in snap["unsourced"])
                     + "。按第 7 节升级，由旧棒裁决：补上原话，或撤销这条修改")
    eff = ctr_effective({"baseline": snap["baseline"], "events": pe})
    if ctr_hash(eff) != snap["effective_hash"]:
        probs.append("【哈希不符】检查点里的基线和修订算不出它记的有效契约")
    card_secs = split_sections(strip_msg_blocks(card))
    want = ctr_render(eff, snap["unsourced"])
    for k in (1, 4, 5):
        mine = (card_secs.get(k) or "").strip()
        if mine != want[k] and not (k == 5 and mine.startswith(want[k] + "\n- 决定｜系列权限由 ")):
            probs.append(f"【内部矛盾】卡片的第 {k} 节和契约渲染出来的不一样（不是脚本照契约生成的，或被改过）")
    n_kind = {k: sum(1 for a in eff.values() if a["kind"] == k) for k in "GNCTDQ"}
    cov = len(msgs) - len([k for k in snap["uncovered"] if k <= len(msgs)])
    brief = ("".join(f"{k}{n_kind[k]} " for k in "GNCTDQ" if n_kind[k]).strip() + f"｜修订 {len(pe)} 条"
             + (f"｜无来源修改 {len(snap['unsourced'])} 条" if snap["unsourced"] else "")
             + (f"｜引文位置漂移 {len(drift)} 条（{'、'.join(drift)}，编号下次 relay 刷新）" if drift else "")
             + f"｜原话覆盖 {cov}/{len(msgs)}"
             + (f"｜证据内容已变 {len(changed)} 个（不计）：{'、'.join(changed)}" if changed else ""))
    return probs, {"brief": brief}


def ctr_open(ws):
    """工作区这张卡对应的那根待开工的棒（新棒开工要对照的契约在它的检查点里）：返回 (检查点, 系列, 棒)；不是契约时代的接力就 None。"""
    m = re.search(r"<!-- handoff-relay series=(\S+) .*? leg=(\d+) ",
                  open(os.path.join(ws, "HANDOFF.md"), encoding="utf8").read())
    s = load_reg(quiet=True)["series"].get(m.group(1)) if m else None
    lg = next((x for x in (s or {}).get("legs", []) if x["n"] == int(m.group(2)) + 1), None) if m else None
    if not s or not lg or not lg.get("checkpoint"):
        return None
    cp, _probs = load_checkpoint(lg["checkpoint"])
    return (cp, s, lg) if cp and cp.get("contract") else None


def ctr_open_text(con, cp, s, lg):
    """新棒 verify 通过后打印的「开工对照」、原话覆盖和回锚提醒。"""
    snap = cp["contract"]
    eff = ctr_effective({"baseline": snap["baseline"], "events": snap["events"]})
    live = [x for x in eff.values() if x["status"] in ("active", "disputed")]
    out = ["开工对照（第一个实质步骤前对照一次；全文在卡片第 1、4、5 节）："]
    for kind, name in (("N", "不做什么"), ("C", "硬约束"), ("D", "决策"), ("Q", "未决")):
        items = [x for x in live if x["kind"] == kind]
        out.append("  " + name + "：" + ("无" if not items else " ／ ".join(f"{x['id']} {x['text']}{ctr_basis(x)}" for x in items)))
    unc = list(snap.get("uncovered") or [])
    how = ("做法：拿第 0 节全部原话（挪进附录的也要读）逐条对一遍契约，在你的状态文件第 9 节追加事件——"
           "① 原话里有、契约里没有的 → ADD；② 条目和原话冲突 → BASELINE_DEFECT，证据明确的再 AMEND；③ 已失效的 → REVOKE"
           "（①②③都带「引文：」原话精确子串和「依据：#n」原话编号）；④ 问进度、催促、不改契约的 → NOCHANGE（覆盖：#4 #5）；⑤ 最后追加一条 ANCHOR。")
    if snap.get("anchor_due") == cp["to_leg"]:
        out.append(f"回锚：你交棒前必须做（{'；'.join(snap.get('anchor_why') or [])}）。relay 会把关：第 9 节要有 ANCHOR 事件，"
                   "第 0 节原话要全部被契约覆盖" + ("，现在没覆盖的是 " + " ".join("#" + str(k) for k in unc) if unc else "") + "。" + how)
    else:
        out.append(f"回锚：第 {snap['anchored_leg'] + ANCHOR_EVERY} 棒强制做" + ("；没覆盖的原话 " + " ".join("#" + str(k) for k in unc)
                   + "（你交棒前顺手处理，下一棒才看得到它们和契约的关系）：" + how if unc else ""))
    return "\n".join(out)


def do_relay(args):
    con = open_db()
    granted_sessions(con)   # v2.2：库里的「点过完全访问」同步进 user-yolo.txt
    sid = args.session
    msgs, _skipped = user_messages(con, sid)
    # 第 2 棒以后的新棒可能一条用户本人打的字都没有（首条消息是脚本生成的接力令，其余是门铃），
    # 原话由整条链提供（generate_card 里的 chain_messages）：本会话是登记在册的一棒就放行。
    # 2026-11-27 修复：此前第 2 棒运行 relay 必被拒，链条到第 2 棒就交不下去。
    if not msgs and not leg_info(load_reg(quiet=True), sid):
        raise SystemExit(f"会话 {sid} 在数据库里没有找到用户原话，无法生成卡片")
    row = session_row(con, sid)
    my_mode = session_mode(con, sid)
    here = os.path.abspath(args.workspace or (row[0] if row and row[0] else os.getcwd()))
    name = (args.series_name or "").strip() if args.series_name else ""
    if name:
        bad = [c for c in name if c in "「」【】|｜\n"]
        if bad or not 2 <= len(name) <= 12:
            raise SystemExit("系列名要 2 到 12 个字，不能带「」【】或竖线")

    model = main_model(con, sid)
    up = []      # v2.1.5：这次接力把系列权限升成 yolo 时记下原来的值，存盘后打印

    def fn(reg):
        info = leg_info(reg, sid)
        # v2.5.7（2026-12-10 达芬奇API·第 47 棒固化；13:55 第 45 棒手改 info[0]→info[1] 应急、没留注释，这次补上）：
        # 这里判的是棒状态、不是系列状态。by_session 是单向的（一个会话只记一个系列），已交过棒的会话显式带
        # --series-name 开新系列时（13:55「派活网页」实测触发）第一分支不成立、落进下面建系列的分支
        # （该分支自己写 by_session，旧系列的归属不动）；不带名字的已交棒会话照旧被「第一次接力」的 guard 拦住。
        if info and info[1].get("status") == "active":
            series_key, s, lg = _series_key(reg, info[0]), info[0], info[1]
        else:
            if not name:
                raise SystemExit("这是本任务第一次接力：请用 --series-name 给一个 2 到 12 字的任务短名（例如：搭子v2、Switch游戏），以后各棒都沿用")
            series_key = "S" + datetime.datetime.now().strftime("%y%m%d-%H%M%S") + "-" + secrets.token_hex(2)
            first_ts = con.execute("SELECT MIN(started_at) FROM model_usage WHERE session_id = ?", (sid,)).fetchone()[0]
            s = {"name": name, "status": "active", "mode": my_mode, "workspace": here,
                 "project": args.project or "", "created": now(), "legs": []}
            lg = {"n": 1, "session": sid, "status": "active", "mode": my_mode,
                  "started": datetime.datetime.fromtimestamp(first_ts / 1000).strftime("%Y-%m-%d %H:%M") if first_ts else now(),
                  "workspace": row[0] if row and row[0] else ""}
            s["legs"].append(lg)
            reg["series"][series_key] = s
            reg["by_session"][sid] = {"series": series_key, "leg": 1}
        n = lg["n"]
        # v2.2：本棒此刻是完全访问，或系列里任一根棒点过（热修之前点的那些）→ 升；只升不降
        _hit = ((n, sid) if my_mode == "yolo" else series_granted(con, s)) if s.get("status") == "active" and s.get("mode") != "yolo" else None
        if _hit:
            # v2.1.5：系列权限跟着本棒的实际模式升，只升不降。update_registry 存盘时重写放行名单；这一笔写进卡片第 5 节。
            up.append(s.get("mode") or "未知")
            s["mode_upgraded"] = {"from": s.get("mode") or "", "at": now(), "leg": _hit[0], "session": _hit[1]}
            s["mode"] = "yolo"
        if lg.get("status") == "handed_off":
            raise SystemExit(f"本会话是「{s['name']}」第{n}棒，已经交过棒；要再接力请由新一棒运行 relay")
        nxt = n + 1
        old_pending = [x for x in s["legs"] if x["n"] == nxt]
        if any(x.get("session") for x in old_pending):
            raise SystemExit(f"「{s['name']}」第{nxt}棒已由会话 {old_pending[0]['session']} 承接，不能重复交棒")
        project, why = resolve_project(args.project, s, row[0] if row else "", here)
        ws = s.get("workspace") or here
        if project.get("root") and os.path.basename(ws.rstrip("/")).startswith("draft-"):
            ws = project["root"]     # 临时对话目录留不住卡片：挪进项目根，新棒一开就在自己目录里看到它
        s["project"], s["workspace"], s["project_why"] = project["id"], ws, why
        # v2.5 契约：没有基线就从状态文件的第 1、4、5 节建；有基线就只接受第 9 节的修订事件。改的是 s["contract"]，
        # 登记簿存盘时才落盘，中途报错不作数
        _st = open(args.state, encoding="utf8").read() if args.state and os.path.isfile(args.state) else None
        if _st is not None:
            _got = split_sections(_st)
            slots = [ln for ln in cp_items(_got.get(6, "")) if CTR_SLOT.search(ln)]
            if slots:
                # v2.5.2：这种行 verify 没法代跑，新棒一开工就 VERIFY FAIL（规则体检·第 9 棒开工时实际发生）。当场报错，不让它进检查点
                raise SystemExit("状态文件第 6 节（验收测试）里有没填的占位符，verify 没法代跑：" + "；".join(f"『{x[:60]}』" for x in slots[:3])
                                 + (f"（共 {len(slots)} 行）" if len(slots) > 3 else "")
                                 + "。这一节每行写一条能直接跑的命令，路径、目录都填真实的（写之前自己跑一遍）；不跑的说明别写成这一行。改完重新运行 relay（本次未登记）")
            docs = doc_lines(cp_items(_got.get(6, "")))
            if docs:
                # v2.5.5：第 4、7 棒两度把文档行写进这一节，新棒一开工就 VERIFY FAIL（检查点不可变，坏行进去了只能下一棒自愈）；当场报错不让它进检查点
                raise SystemExit("状态文件第 6 节（验收测试）里有文档行、不是裸命令：" + "；".join(f"『{x[:60]}』" for x in docs[:3])
                                 + (f"（共 {len(docs)} 行）" if len(docs) > 3 else "")
                                 + "。verify 把整行喂给 bash：反引号会成命令替换、说明文字会成命令名，退出码恒 127。"
                                 + "这一节每行只写一条能直接跑的命令（写之前自己跑一遍），说明写第 7 节或卡片。改完重新运行 relay（本次未登记）")
        else:
            _old = open(os.path.join(ws, "HANDOFF.md"), encoding="utf8").read() if os.path.isfile(os.path.join(ws, "HANDOFF.md")) else ""
            _h = re.search(r"<!-- handoff-card v1 session=(\S+?) generated=", _old)
            _got = {k: v for k, v in split_sections(strip_msg_blocks(_old)).items() if k <= 5} if _h and _h.group(1) == sid else {}
        ctr = ctr_apply(s, n, _got, _st, chain_messages(con, s, n))
        if (ctr.get("snapshot") or {}).get("refreshed"):
            print("契约修订的来源编号随链漂移，已按引文重新定位（引文没变，只是位置）：" + "；".join(ctr["snapshot"]["refreshed"]))
        token = secrets.token_hex(8)
        info = generate_card(con, sid, ws, f"{s['name']}·第{n}棒→第{nxt}棒", args.state,
                             {"series_id": series_key, "series": s, "name": s["name"], "n": n, "nxt": nxt, "token": token, "mode": s["mode"]},
                             contract=ctr)
        problems, ok, total, tok = verify_card(con, sid, ws)
        idx = "\n".join(f"  #{k} 第{g}棒 {st} {ln} 字 | {hd}" for k, (g, st, ln, hd) in enumerate(info["list"], 1))
        if problems:
            raise SystemExit("VERIFY FAIL\n  - " + "\n  - ".join(problems) + "\n原话编号（第 5 节写「依据 #n」用）：\n" + idx
                             + "\n修好状态文件后重新运行 relay（本次未登记）")
        first = (
            f"【接力令】token={token}\n"
            f"你是「{s['name']}」系列的第 {nxt} 棒，接第 {n} 棒（旧会话 {sid}）继续同一件任务。系列名「{s['name']}」和棒次不要改。\n"
            f"1. 读交接卡片 {info['path']}（同目录有 HANDOFF.appendix.md 就一并读），再运行 python3 ~/.zcode/hooks/handoff_card.py "
            f"verify --session {sid} --workspace {ws}，看到 VERIFY OK 才开工。\n"
            f"2. 按卡片第 3 节「未完成与下一步」从中断处直接接着做：已完成的不重做，口径以卡片第 0 节用户原话和第 4 节为准，"
            f"不向用户复述卡片内容。\n"
            f"   verify 打印的「开工对照」（不做什么、硬约束、决策、未决）在第一个实质步骤前对照一次；契约（卡片第 1、4、5 节）要改，"
            f"只能按卡片第 7 节丁，在状态文件第 9 节追加带原话引文的修订事件。\n"
            f"3. VERIFY OK 就直接做：不用向旧会话报到、不用停下等裁决（2026-12-03 起默认不监管）。VERIFY FAIL 的每一项都是风险信号：先按问题行的提示处理"
            f"（卡片类的按恢复命令运行 restore 再重新 verify），处理不了才停手升级——运行 python3 ~/.zcode/hooks/handoff_card.py checkin --session 本会话ID --text '<风险信号和差异>'，"
            f"照脚本输出用 SendToSession 给旧会话 {sid} 发门铃，并在回复里向用户报一行；发完立即结束本回合：不做小步骤、不思考、不调用任何工具，等裁决到了再继续"
            f"（不要用 WaitSessions 等裁决。Eric 2026-11-30：给旧对话发完裁决就停止思考暂停，等裁决信息发来的再继续——新棒还醒着，裁决就送不进来）。"
            f"裁决由脚本送进本会话（钩子注入或门铃），读到后照办。要改已定的决策、即将做破坏性或不可逆的操作，同样先升级；上限（2 次）见卡片第 7 节。"
            f"升级后你没停下、还在思考或跑工具时，旧棒才会先中断你这一次执行再送裁决（兜底）；被中断的步骤从中断处接着做，已做完的不重做。\n"
        )
        fm_path = os.path.join(ws, "HANDOFF.first-message.md")
        open(fm_path, "w", encoding="utf8").write(first)
        # v2.3：卡片校验通过之后才出检查点（独占创建、不覆盖）；同一根棒重新 relay 时，上一次出的检查点作废（文件留着，链条只认有效的）
        cp = build_checkpoint(series_key, s, n, nxt, token, sid, info, args.state, fm_path, my_mode)
        cp_path = write_checkpoint(cp)
        for x in s.get("checkpoint_log", []):
            if x.get("status") == "active" and x.get("seq") == nxt:
                x["status"] = "superseded"
        s.setdefault("checkpoint_log", []).append({"seq": nxt, "handoff_id": cp["handoff_id"], "path": cp_path,
                                                   "card_hash": cp["card_hash"], "status": "active", "created": cp["created_at"],
                                                   "previous_checkpoint_hash": cp["previous_checkpoint_hash"],
                                                   "previous_checkpoint_seq": cp["previous_checkpoint_seq"]})
        s["active_checkpoint"] = dict(s["checkpoint_log"][-1])
        s["legs"] = [x for x in s["legs"] if x["n"] != nxt]
        s["legs"].append({"n": nxt, "session": None, "status": "pending", "token": token, "created": now(),
                          "created_ts": int(time.time() * 1000), "handoff": info["path"], "first_message": fm_path,
                          "workspace": ws, "mode": s["mode"], "project": project["id"], "model": model,
                          "claim": {"session": sid, "ts": int(time.time() * 1000)},
                          "handoff_id": cp["handoff_id"], "checkpoint": cp_path})
        lg.update({"status": "handed_off", "handoff": info["path"], "handed_off": now()})
        s["updated"] = now()
        return series_key, s, lg, n, nxt, token, first, fm_path, info, ws, project, why

    reg, r = update_registry(fn)
    series_key, s, lg, n, nxt, token, first, fm_path, info, ws, project, why = r
    skipped = info["skipped"]
    print(f"VERIFY OK｜会话 {sid}｜原话逐字一致｜卡片约 {info['tokens']} token（挪进附录：{','.join(map(str, info['moved'])) or '无'}）")
    print(f"系列：「{s['name']}」｜ID {series_key}｜本会话＝第{n}棒｜下一棒＝第{nxt}棒｜链权限＝{s['mode'] or '未知'}")
    if up:
        print(f"系列权限：{up[0]}→yolo｜本棒此刻是完全访问，或系列里前面的棒被 Eric 点过完全访问；以后各棒和子代理都自动放行工具调用，破坏性命令要问 Eric；"
              "平台给新棒的模式仍是变更前确认，界面上要改字样得手动切一次（已写进卡片第 5 节）")
    print(f"项目：{why}｜卡片：{info['path']}")
    if info.get("contract"):
        ctr = info["contract"]
        _eff = ctr_effective(ctr)
        _kinds = " ".join(f"{k}×{sum(1 for a in _eff.values() if a['kind'] == k)}" for k in "GNCTDQ"
                          if any(a["kind"] == k for a in _eff.values()))
        _n_unc = len(ctr["uncovered"])
        print(f"契约：{ctr['note'] or '沿用契约基线（第 ' + str(ctr['created_leg']) + ' 棒建）'}｜{_kinds}｜本次修订 {ctr['applied']} 条生效、"
              f"{ctr['skipped']} 条之前已记｜原话覆盖 {len(info['list']) - _n_unc}/{len(info['list'])}"
              + (f"（没覆盖：{'、'.join('#' + str(k) for k in ctr['uncovered'])}）" if _n_unc else ""))
        _basis = [f"  {a['id']} {a['text']}{ctr_basis(a)}" for a in _eff.values() if a["status"] in ("active", "disputed")]
        if _basis:
            print("契约条目的依据（下一棒 verify 的开工对照里也带；改哪一条，第 9 节的「依据：#n」从这里对照）：\n" + "\n".join(_basis))
        _mine = [e["key"] for e in ctr["events"] if e["op"] == "ANCHOR" and e.get("leg") == n]
        if _mine:
            print(f"回锚：本棒已做（{'、'.join(_mine)}）")
        if ctr["anchor_why"]:
            print(f"回锚：下一棒交棒前必须做（{'；'.join(ctr['anchor_why'])}）；它 relay 时第 9 节要有 ANCHOR、原话要全部被契约覆盖"
                  + ("，现在没覆盖的是 " + " ".join("#" + str(k) for k in ctr["uncovered"]) if _n_unc else ""))
        elif _n_unc:
            print("回锚：下一棒不用强制做；没覆盖的原话它交棒前会顺手处理（verify 会列给它）")
    print(f"接力首消息文件：{fm_path}")
    print(f"检查点：{s['active_checkpoint']['path']}｜handoff_id {s['active_checkpoint']['handoff_id']}｜不可变；新棒开工先过恢复验收（verify）")
    print("原话编号（第 5 节「依据 #n」用）：")
    for k, (g, st, ln, hd) in enumerate(info["list"], 1):
        print(f"  #{k} 第{g}棒 {st} {ln} 字 | {hd}")
    print("接力指令（照做；标题、参数、首消息都用下面的原文，不要另拟）：")
    print(f"① RenameSession 本会话（{sid}）→ 标题「{leg_title(s, n)}」")
    print_build(s, next(x for x in s["legs"] if x["n"] == nxt), first)
    print("④ 向用户只报一行就结束本回合（之后默认没有你的事：新棒过恢复验收就自己做，遇到风险信号才升级找你）：")
    print(f"   已接力「{s['name']}」第{n}棒→第{nxt}棒，新会话已自动开工（项目「{project['name']}」）。")
    print(f"   建会话没成时改说：建会话没成，「{s['name']}」第{nxt}棒已登记，任何会话会自动补建，不用你操作。")
    print("   然后立即结束本回合，不要再调用任何工具（尤其不要用 WaitSessions 等新棒：你一忙，新棒的升级请求就送不进来）。")
    print(f"   新棒遇到风险信号发来升级请求时（钩子注入或门铃）运行 python3 ~/.zcode/hooks/handoff_card.py inbox --session {sid} 读取，再用 rule 裁决。")
    if skipped:
        print(f"当成系统插入而跳过 {len(skipped)} 条（扫一眼，确认里面没有用户本人打的话）：")
        for x in skipped:
            print("   跳过：", x)


def _series_key(reg, s):
    for k, v in reg["series"].items():
        if v is s:
            return k
    raise SystemExit("登记簿数据不一致：找不到这个系列")


def do_build(args):
    """给待接力的棒补建会话（Eric 2026-11-27：接力不许要用户操作）。任何会话都能代建：
    先在登记簿占位（同一根棒同一时间只有一个会话在建），再打印建会话三步；--release 放弃占位。"""
    con = open_db()
    me = args.session
    my_model = main_model(con, me)

    def release(reg):
        for s in reg["series"].values():
            for lg in s["legs"]:
                if lg.get("status") == "pending" and lg.get("token") == args.token:
                    c = lg.get("claim") or {}
                    if c and c.get("session") != me:
                        raise SystemExit(f"「{s['name']}」第{lg['n']}棒是会话 {c.get('session')} 在占位建，本会话不能替它放弃")
                    lg["claim"] = None
                    return s, lg
        raise SystemExit(f"登记簿里没有令牌 {args.token} 对应的待接力棒（可能已经建成）")

    def fn(reg):
        if args.release:
            return release(reg), "released"
        cand = [p for p in pending_legs(reg) if not args.token or p[2].get("token") == args.token]
        ready = [p for p in cand if not live_claim(p[2])]
        if not ready:
            if not cand:
                used = next(((x, y) for x in reg["series"].values() for y in x["legs"]
                             if args.token and y.get("consumed")
                             and args.token in (y.get("bound_token"), y.get("token"), y.get("handoff_id"))), None)
                print("没有需要代建的棒" + (f"：handoff_id 已被会话 {used[1]['consumed'].get('session')} 消费（{used[1]['consumed'].get('at')}），"
                                          f"「{used[0]['name']}」第{used[1]['n']}棒已经建成，不重复建" if used else ""))
            else:
                s, lg = cand[0][1], cand[0][2]
                print(f"没有需要代建的棒：「{s['name']}」第{lg['n']}棒由会话 {(lg.get('claim') or {}).get('session')} 在占位建，等它建成或占位过期")
            return None
        s, lg = ready[-1][1], ready[-1][2]          # 最早到线的先建
        if not lg.get("project"):
            project, why = resolve_project(None, s, "", lg.get("workspace"))   # 旧版登记的棒没定项目，这里补上
            s["project"], lg["project"] = project["id"], project["id"]
            lg["model"] = my_model
            s["project_why"] = why
        lg["claim"] = {"session": me, "ts": int(time.time() * 1000)}
        s["updated"] = now()
        return (s, lg), "claimed"

    r = update_registry(fn)[1]
    if r is None:
        return
    (s, lg), kind = r
    if kind == "released":
        print(f"已放弃占位：「{s['name']}」第{lg['n']}棒，任何会话读到登记簿会代建")
        return
    try:
        first = open(lg["first_message"], encoding="utf8").read()
    except OSError:
        update_registry(release)   # 首消息读不出来就别占着位，否则别的会话也建不了
        raise SystemExit(f"首消息文件读不出来：{lg.get('first_message')}（请由旧会话重新运行 relay；占位已放弃）")
    print(f"① 本会话已占位：「{s['name']}」第{lg['n']}棒｜{s.get('project_why') or ''}｜卡片 {lg.get('handoff', '')}｜{CLAIM_MS // 60000} 分钟内由本会话建")
    print_build(s, lg, first)
    print("三步做完就继续本会话原来在做的事，不需要用户做任何事。")


def do_adopt(args):
    con = open_db()
    sid = args.session
    if not session_row(con, sid):
        raise SystemExit(f"数据库里没有会话 {sid}")
    key = args.token or args.series

    def fn(reg):
        if args.token:
            for k, s in reg["series"].items():
                for lg in s["legs"]:
                    if lg.get("status") == "pending" and lg.get("token") == args.token:
                        bind(reg, k, lg, sid, session_row(con, sid)[0])
                        return k, s, lg
            cur = reg["by_session"].get(sid)     # v2.3：消费这个 handoff_id 的会话再 adopt 一次不算错（幂等）
            mine = next((y for y in reg["series"].get(cur["series"], {}).get("legs", []) if y["n"] == cur["leg"]), None) if cur else None
            if mine and args.token in (mine.get("bound_token"), mine.get("token")) and (mine.get("consumed") or {}).get("session") == sid:
                return cur["series"], reg["series"][cur["series"]], mine
            used = next(((x, y) for x in reg["series"].values() for y in x["legs"]
                         if args.token in (y.get("bound_token"), y.get("token")) and y.get("consumed")), None)
            if used:
                raise SystemExit("找不到这个令牌对应的待接力棒（可能已被承接，或系列已关闭）：handoff_id "
                                 f"{used[1].get('handoff_id') or '（旧格式）'} 已被会话 {used[1]['consumed'].get('session')} 消费"
                                 f"（{used[1]['consumed'].get('at')}），「{used[0]['name']}」第{used[1]['n']}棒已经建成，拒绝重复建棒。"
                                 "本会话若是带着这个令牌建出来的，就是重复会话：停手，只向用户报一行")
            raise SystemExit("找不到这个令牌对应的待接力棒（可能已被承接，或系列已关闭）")
        k, s = find_series(reg, args.series)
        pend = [lg for lg in s["legs"] if lg.get("status") == "pending"]
        if not pend:
            raise SystemExit(f"「{s['name']}」现在没有待接力的棒")
        lg = pend[0]
        bind(reg, k, lg, sid, session_row(con, sid)[0])
        return k, s, lg

    reg, (k, s, lg) = update_registry(fn)
    prev = [x for x in s["legs"] if x["n"] == lg["n"] - 1]
    old = prev[0]["session"] if prev else ""
    print(f"已登记：本会话（{sid}）＝「{s['name']}」第{lg['n']}棒｜上一棒 {old}｜链权限＝{s['mode'] or '未知'}")
    print(f"接着做：① RenameSession 本会话 → 标题「{leg_title(s, lg['n'])}」；② 按首消息文件 {lg.get('first_message', '')} 开工"
          f"（先读卡片 {lg.get('handoff', '')} 并运行其中的校验命令，看到 VERIFY OK 就直接做，不用向旧会话 {old} 报到）；③ VERIFY FAIL 是风险信号：先按问题行的提示处理，处理不了才按卡片第 7 节停手升级。")




VERDICT_TEXT = {   # v2.5.3：六种判定各配一句人话（判定行的文字）
    "startup": "startup＝启动保护期，不做经济提醒",
    "forced": "forced＝已到 60 万安全上限，必须接力",
    "hard": "hard＝再加 3 个请求就到 60 万，下一个自然边界必须接力",
    "relay": "relay＝接力比继续省，做完手头这一步并验证完就换",
    "soft": "soft＝同对话压缩接力比开新对话省，到自然边界做一次压缩 pass（状态文件增量→soft 校验提交→同对话继续），不开新对话；压缩连续两次失败或命中回退条件才硬接力",
    "observe": "observe＝经济性提示，不是收尾指令，照常做",
    "continue": "continue＝继续",
    "nodata": "nodata＝最近一个请求没有输入记录（被取消或出错），不做经济判定；安全上限照常判断",
}


def cost_inputs(con, sid):
    """本会话每个请求的单次输入（v2.5.4）：库里的列值 model_usage.input_tokens 和 API 回包记录 raw_usage_json.inputTokens 取较大者
    （口径相同：都是一个请求的输入，缓存读是其中一部分、不重复相加）；两边都没有（被取消、出错的请求）记 None。
    返回 (整条序列含 None, 有值的序列, 两边都有的请求数, 只有 API 回包值的请求数)。"""
    has_raw = any(r[1] == "raw_usage_json" for r in con.execute("PRAGMA table_info(model_usage)"))
    rows = con.execute("SELECT input_tokens" + (", raw_usage_json" if has_raw else ", 0")
                       + " FROM model_usage WHERE session_id = ? ORDER BY started_at, rowid", (sid,)).fetchall()
    seq, both, api_only = [], 0, 0
    for col, raw in rows:
        c = col if isinstance(col, int) and col > 0 else None
        a = None
        if has_raw and isinstance(raw, (str, bytes)):
            try:
                d = json.loads(raw)
            except ValueError:
                d = None
            if isinstance(d, dict) and isinstance(d.get("inputTokens"), int) and not isinstance(d["inputTokens"], bool) and d["inputTokens"] > 0:   # 布尔值是 int 的子类：true 不算输入（第 12 棒终审）
                a = d["inputTokens"]
        if c and a:
            both += 1
        elif a:
            api_only += 1
        seq.append(c if a is None else (a if c is None else max(c, a)))
    return seq, [x for x in seq if x], both, api_only


def growth_of(ins):
    """每请求增量（v2.5.4，Eric 2026-12-05 点名「增量取中位数并截尾」）：最近 10 个请求的增量，负的按 0、超过 GROWTH_CAP 的截到 GROWTH_CAP，
    取中位数；不足 11 个请求有多少取多少，只有 1 个请求时为 0。返回 (增量, 这个窗口里被截尾的个数)。"""
    k = min(10, len(ins) - 1)
    if not k:
        return 0.0, 0
    ds = sorted(min(GROWTH_CAP, max(0, ins[i] - ins[i - 1])) for i in range(len(ins) - k, len(ins)))
    return (ds[(len(ds) - 1) // 2] + ds[len(ds) // 2]) / 2, sum(1 for i in range(len(ins) - k, len(ins)) if ins[i] - ins[i - 1] > GROWTH_CAP)


def old_lines(n, last):
    """取消掉的旧线留作统计字段（v2.5.4）：请求数≥25、≥40，单次输入≥10 万、≥15 万，各 0 或 1；只记录，不参与判定。
    n＝全部请求数，含没有输入记录的（第 12 棒终审：旧哨兵数的是 COUNT(*)，有取消行时按有值的请求数记会和哨兵留痕对不上）。"""
    return int(n >= 25), int(n >= 40), int(last >= 100000), int(last >= 150000)


def cost_eval(ins, latest_missing, remaining=None):
    """比账的纯计算（v2.5.4 抽出来，给 do_cost 和回放统计 rules-review/cost_stats_20261205.py 共用；不打印、不写盘）。
    ins＝本会话有值的单次输入序列（至少 1 个）；latest_missing＝最近一个请求没有输入记录；remaining＝显式给的剩余请求数（None 就查历史剩余寿命表自动判）。"""
    last, n = ins[-1], len(ins)
    growth, capped = growth_of(ins)

    def cont(r):
        return sum(last + growth * i for i in range(1, r + 1))

    def traj(m):   # 新会话第 1～m 个请求的单次输入：先按本会话早期实测，不够就按每请求增量往后接
        return ins[:m] if n >= m else ins + [last + growth * (i + 1) for i in range(m - n)]

    def relay(r):  # 旧棒收尾 3 个请求 ＋ 新棒开工 11 个 ＋ 新会话再跑 r 个请求（隐性成本全在这里；v2.4 起裁决、晚到门铃按 0）
        return sum(last + growth * i for i in range(1, WRAP_REQUESTS + 1)) + sum(traj(OPEN_REQUESTS + r))

    s0 = ins[0]     # v2.6 软接力：压缩后的单次输入水平≈首请求（系统规则＋状态文档＋最近窗口），和硬接力的 traj 同口径
    def soft_c(r):  # v2.6 软接力＝压缩 pass SOFT_COMPRESS_REQUESTS 个按当前输入 ＋ 之后 r 个从 s0 按增量长（没有新棒开工 11 个的重定位税）
        return (sum(last + growth * i for i in range(1, SOFT_COMPRESS_REQUESTS + 1))
                + sum(s0 + growth * i for i in range(r)))

    e = {"n": n, "last": last, "growth": growth, "capped": capped, "missing": latest_missing,
         "cont": cont, "relay": relay, "soft": soft_c, "s0": s0, "remaining": remaining}
    if remaining is not None:
        e["s"] = 1 - relay(remaining) / cont(remaining)
        e["ss"] = 1 - soft_c(remaining) / cont(remaining)
        if latest_missing:
            e["v"] = "nodata"
        elif e["ss"] >= RELAY_MARGIN and soft_c(remaining) <= relay(remaining):
            e["v"] = "soft"     # 三方比账：软接力省过门槛且不比硬接力贵（v2.6）
        elif e["s"] >= RELAY_MARGIN:
            e["v"] = "relay"
        else:
            e["v"] = "continue"
        return e
    tier = max((t for t in COST_R_TABLE if last >= t[0]), key=lambda t: t[0])
    r25, r50 = tier[1], tier[2]
    e.update(tier=tier, r25=r25, r50=r50, s25=1 - relay(r25) / cont(r25), s50=1 - relay(r50) / cont(r50),
             ss25=1 - soft_c(r25) / cont(r25), ss50=1 - soft_c(r50) / cont(r50))
    # 判定顺序：安全上限 → 启动保护期 → 硬线接近（安全提醒，数据缺失时照常判；两者都照旧开新对话，软接力只管经济档）
    # → 数据缺失不做经济判定 → 经济档三方比账（v2.6：软接力省过门槛、两档都不比硬接力贵，才判 soft）
    soft_wins = soft_c(r25) <= relay(r25) and soft_c(r50) <= relay(r50)
    if last >= HARD_INPUT:
        e["v"] = "forced"
    elif n < STARTUP_REQUESTS:
        e["v"] = "startup"
    elif last + HARD_HORIZON * growth >= HARD_INPUT:
        e["v"] = "hard"
    elif latest_missing:
        e["v"] = "nodata"
    elif soft_wins and e["ss50"] >= RELAY_MARGIN_AUTO and e["ss25"] >= 0:
        e["v"] = "soft"
    elif e["s50"] >= RELAY_MARGIN_AUTO and e["s25"] >= 0:
        e["v"] = "relay"
    elif max(e["ss50"], e["s50"]) >= OBSERVE_MARGIN:
        e["v"] = "observe"
    else:
        e["v"] = "continue"
    return e


def log_cost(sid, mode, e, src, o):
    """每次比账追加一行到 COST_LOG（v2.5.4，后悔值统计的原料；统计脚本 rules-review/cost_stats_20261205.py）：只追加、不改旧行；写不进去不影响比账。"""
    try:
        os.makedirs(os.path.dirname(COST_LOG), exist_ok=True)
        base = (f"{now()} sid={sid} mode={mode} n={e['n']} x={e['last']} g={e['growth']:g} cap={e['capped']} src={src}"
                f" miss={int(e['missing'])} old25={o[0]} old40={o[1]} old10={o[2]} old15={o[3]}")
        if mode == "explicit":
            line = (f"{base} r={e['remaining']} cont={round(e['cont'](e['remaining']))} relay={round(e['relay'](e['remaining']))}"
                    f" soft={round(e['soft'](e['remaining']))} s={e['s'] * 100:+.1f} ss={e['ss'] * 100:+.1f} v={e['v']}")
        else:
            line = (f"{base} r25={e['r25']} r50={e['r50']} cont25={round(e['cont'](e['r25']))} relay25={round(e['relay'](e['r25']))}"
                    f" cont50={round(e['cont'](e['r50']))} relay50={round(e['relay'](e['r50']))}"
                    f" soft25={round(e['soft'](e['r25']))} soft50={round(e['soft'](e['r50']))} s0={round(e['s0'])}"
                    f" s25={e['s25'] * 100:+.1f} s50={e['s50'] * 100:+.1f} ss25={e['ss25'] * 100:+.1f} ss50={e['ss50'] * 100:+.1f} v={e['v']}")
        with open(COST_LOG, "a", encoding="utf8") as f:
            f.write(line + "\n")
    except OSError:
        pass


def do_cost(args):
    con = open_db()
    seq, ins, both, api_only = cost_inputs(con, args.session)
    if not seq:
        raise SystemExit("用量库里还没有这个会话的记录，没法比账")
    if args.remaining is not None and args.remaining < 1:
        raise SystemExit("--remaining 要给 1 以上的整数（估任务还剩多少个请求）；不给就按历史表自动判")
    if not ins:
        print("VERDICT=nodata S25=- S50=- R25=- R50=- X=0K G=0.0K CAP=0 SRC=0 OLD25=0 OLD40=0 OLD10=0 OLD15=0")
        print("比账（千 token；数据＝用量库 model_usage，只算输入）：这个会话的请求都没有输入记录（被取消或出错），没有数可比，安全上限也没有数可判。")
        print("判定：" + VERDICT_TEXT["nodata"])
        return
    missing = seq[-1] is None   # v2.5.4：最近一个请求没有输入记录＝数据缺失，不做经济判定（安全上限照常判断）
    e = cost_eval(ins, missing, args.remaining)
    last, n = e["last"], e["n"]

    def pct(x):
        return f"{x * 100:+.1f}%"

    xk, gk = round(last / 1000), e["growth"] / 1000
    src = "2" if both == n else ("1" if not both and api_only in (0, n) else "M")   # 2＝每个请求两边都有；1＝全都只有同一边；M＝混着
    o = old_lines(len(seq), last)   # 按全部请求数记（含没有输入记录的）；n 只是有值的请求数
    tail = f"CAP={e['capped']} SRC={src} OLD25={o[0]} OLD40={o[1]} OLD10={o[2]} OLD15={o[3]}"
    k = min(10, n - 1)
    cap_k = GROWTH_CAP // 1000
    how = (f"每请求约增 {round(gk, 1)}K（取法：最近 {k} 个增量的中位数，负的按 0，超过 {cap_k} 千的截到 {cap_k} 千"
           + (f"，这次截掉了 {e['capped']} 个" if e["capped"] else "") + "）。")
    if both == n:
        from_src = "输入取库里的列值和 API 回包记录的较大者。"
    elif both or api_only not in (0, n):
        from_src = "输入取库里的列值和 API 回包记录的较大者（部分请求只有一边的记录）。"
    elif api_only:
        from_src = "输入只有 API 回包记录一个来源（库里的列值这边没有数）。"
    else:
        from_src = "输入只有库里的列值一个来源（这个用量库里没有可用的 API 回包记录）。"
    head = f"比账（千 token；数据＝用量库 model_usage，只算输入）：本会话 {n} 个请求，最近单次输入 {xk}K，" + how + from_src
    log_cost(args.session, "explicit" if args.remaining is not None else "auto", e, src, o)
    if args.remaining is not None:   # 显式给了 --remaining：只按这一个剩余数算（v2.5.3）
        r = args.remaining
        print(f"VERDICT={e['v']} S25=- S50=- S={pct(e['s'])} SS={pct(e['ss'])} R={r} X={xk}K G={gk:.1f}K {tail}")
        print(head + f"显式给了 --remaining {r}，只按这一个剩余数算。")
        print(f"继续（再跑 {r} 个请求）≈ {round(e['cont'](r) / 1000)}K｜硬接力（收尾 {WRAP_REQUESTS}＋新棒开工 {OPEN_REQUESTS}"
              f"＋新会话 {r} 个请求）≈ {round(e['relay'](r) / 1000)}K｜软接力（压缩 pass {SOFT_COMPRESS_REQUESTS} 个＋压缩后按首请求水平 {round(e['s0'] / 1000)}K 起长）≈ {round(e['soft'](r) / 1000)}K；"
              f"省：硬 {pct(e['s'])}、软 {pct(e['ss'])}，省到 {round(RELAY_MARGIN * 100)}% 才判。")
    else:
        r25, r50 = e["r25"], e["r50"]
        print(f"VERDICT={e['v']} S25={pct(e['s25'])} S50={pct(e['s50'])} SS25={pct(e['ss25'])} SS50={pct(e['ss50'])} R25={r25} R50={r50} X={xk}K G={gk:.1f}K {tail}")
        print(head + f"剩余请求数取自本机近 7 天历史表（单次输入到 {e['tier'][0] // 1000}K 这一档后：p25 还跑 {r25} 个、p50 还跑 {r50} 个）。")
        print(f"继续 ≈ {round(e['cont'](r50) / 1000)}K｜硬接力 ≈ {round(e['relay'](r50) / 1000)}K"
              f"（收尾 {WRAP_REQUESTS}＋新棒开工 {OPEN_REQUESTS}＋新会话跑剩余请求）｜软接力 ≈ {round(e['soft'](r50) / 1000)}K"
              f"（压缩 pass {SOFT_COMPRESS_REQUESTS} 个按当前输入＋压缩后按首请求水平 {round(e['s0'] / 1000)}K 起长，省掉新棒开工 {OPEN_REQUESTS} 个的重定位）；"
              f"中位情形省：硬 {pct(e['s50'])}、软 {pct(e['ss50'])}，保守情形省：硬 {pct(e['s25'])}、软 {pct(e['ss25'])}。")
    if missing:
        print("最近一个请求没有输入记录（被取消或出错）：不做经济判定，安全上限照常判断；等下一个有记录的请求进来再比。")
    print("判定：" + VERDICT_TEXT[e["v"]])


def do_soft(args):
    """软接力的压缩校验与提交（v2.6；Eric 2026-12-10「同对话压缩接力」提案、2026-12-11「可以，就这么做」）。
    两阶段提交：①预检（第 2、3 节写实、契约的第 1/4/5 节照抄、第 2 节产物路径在）——不过就不落盘，
    模型改状态文件再跑，旧上下文不裁；和上一代比体量是注记项、不拦（缩水只提醒核遗忘预算第 7 条）；
    ②过了才写只读世代检查点（含状态全文、可回滚）、登记簿记世代、打遗忘预算清单。
    软世代在同一份状态文件上演进：第 N+1 代增量更新第 N 代那份，不另起新文件（Eric 2026-12-10：后边的接力文件都在第一份上面改）。"""
    state = args.state
    if not state or not os.path.isfile(state):
        raise SystemExit(f"soft --state 要给一个存在的状态文件：{state}")
    text = open(state, encoding="utf8").read()
    secs = split_sections(text)
    probs, notes = [], []
    for num, need in ((2, "已完成清单"), (3, "未完成与下一步")):
        body = (secs.get(num) or "").strip()
        if not body or CTR_PLACEHOLDER.match(body):
            probs.append(f"【缺节】第 {num} 节（{need}）缺或为空——压缩文档是此后唯一的工作依据，第 {num} 节必须写实")
    arts = [cp_describe(p) for p in cp_paths(secs.get(2, ""))]
    for d in arts:
        if d["kind"] == "missing":
            probs.append(f"【产物不见】第 2 节列的路径不存在：{d['path']}（第 2 节只列不会再变的产物）")
    reg = load_reg(quiet=True)
    hit = reg["by_session"].get(args.session)
    s = reg["series"].get(hit["series"]) if hit else None
    lg = next((x for x in s["legs"] if x.get("n") == hit.get("leg")), None) if s and hit else None
    contract = (s or {}).get("contract")
    if contract:
        want = ctr_render(ctr_effective(contract), contract.get("unsourced") or [])
        for k in (1, 4, 5):
            mine = (secs.get(k) or "").strip()
            if mine and ctr_norm(mine) != ctr_norm(want[k]):
                probs.append(f"【照抄不符】第 {k} 节和契约渲染出来的不一样（有契约后第 1/4/5 节至多照抄；改语义要在第 9 节追加修订事件）")
    key = (hit or {}).get("series") or ("solo-" + args.session[:8])
    softdir = os.path.join(SOFT_DIR, key)
    prev_files = sorted(f for f in (os.listdir(softdir) if os.path.isdir(softdir) else []) if f.startswith("cp-soft-"))
    gen = len(prev_files) + 1
    prev_ref, prev_len = None, 0
    if prev_files:
        try:
            prev = json.load(open(os.path.join(softdir, prev_files[-1]), encoding="utf8"))
            prev_ref = {"file": prev_files[-1], "state_sha256": prev.get("state_sha256")}
            prev_len = len(prev.get("state_text") or "")
            if prev_len and len(text) * 2 < prev_len:
                notes.append(f"状态体量缩到上一代的一半以下（{prev_len}→{len(text)} 字符）：按遗忘预算清单第 7 条核过再认账")
        except (OSError, ValueError):
            notes.append("上一代检查点读不出来，体量对比没做")
    if probs:
        print("SOFT-FAIL（检查点没写、旧上下文没裁；改完状态文件再跑 soft，重跑不占世代号）")
        for p in probs:
            print("  " + p)
        raise SystemExit(1)
    cp = {
        "schema_version": 1, "kind": "soft", "gen": gen,
        "series_id": (hit or {}).get("series"), "leg": lg.get("n") if lg else None,
        "session": args.session, "created_at": now(),
        "state_path": os.path.abspath(state), "state_sha256": file_hash(state), "state_text": text,
        "artifacts": arts,
        "contract_baseline_hash": ctr_hash(contract["baseline"]) if contract else None,
        "prev": prev_ref, "notes": notes,
    }
    os.makedirs(softdir, exist_ok=True)
    cp_path = os.path.join(softdir, f"cp-soft-{gen:03d}-{args.session[:8]}.json")
    fd = os.open(cp_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o400)
    with os.fdopen(fd, "w", encoding="utf8") as f:
        json.dump(cp, f, ensure_ascii=False, indent=1)
        f.flush()
        os.fsync(f.fileno())
    if s and lg:
        def fn(reg):
            s2 = reg["series"].get(hit["series"]) or {}
            lg2 = next((x for x in s2.get("legs", []) if x.get("n") == hit.get("leg")), None)
            if lg2 is not None:
                lg2["soft_gens"] = gen
                lg2["soft_last"] = cp_path
            return gen
        update_registry(fn)
    print(f"SOFT-OK 第 {gen} 代已提交：{cp_path}")
    if notes:
        print("注记：" + "；".join(notes))
    print("遗忘预算清单（提交前已机械核过产物路径和体量；下面这些在回复里逐条自答，哪条露馅就改状态文件再跑一次 soft＝下一代）：")
    for i, q in enumerate(FORGET_BUDGET, 1):
        print(f"  {i}. {q}")
    print("提交后同对话继续干活：此后以这份状态文件为工作依据，压缩前的内容不必重读；到线再判 soft＝第 "
          f"{gen + 1} 代（增量更新这份文件，不另起新文件）。")
    print("只有压缩连续两次 FAIL、或命中回退条件（任务分叉／会话被污染／模型·权限·工具集变了／长期暂停后恢复／状态包逼近预算）才硬接力开新对话。")


def do_status(args):
    reg = load_reg()
    projects = list_projects()
    if not reg["series"]:
        print("登记簿是空的：还没有任何系列")
        return
    for key, s in sorted(reg["series"].items(), key=lambda kv: kv[1].get("created", "")):
        print(f"「{s['name']}」｜{key}｜{s.get('status')}｜链权限 {s.get('mode') or '未知'}｜工作区 {s.get('workspace', '')}")
        for lg in sorted(s["legs"], key=lambda x: x["n"]):
            who = lg.get("session") or ("待接力·令牌 " + lg.get("token", "") + pend_note(lg, projects) if lg.get("status") == "pending" else "—")
            print(f"   第{lg['n']}棒 {lg.get('status')} {who} {lg.get('handed_off') or lg.get('started') or lg.get('created') or ''}")


def do_leginfo(args):
    """诊断用：一个会话 ID 在登记簿里记的是哪个系列的第几棒、什么状态（by_session 是单向的，接力查不到归属时用它核对）。"""
    reg = load_reg(quiet=True)
    hit = reg["by_session"].get(args.session)
    if not hit:
        print(f"登记簿没有这个会话的归属：{args.session}（by_session 查不到；没登记过接力的会话本来就查不到）")
        return
    s = reg["series"].get(hit["series"])
    if not s:
        print(f"归属指向的系列不在登记簿里：{args.session} → {hit['series']}")
        return
    lg = next((x for x in s["legs"] if x.get("n") == hit.get("leg")), None)
    if lg is None:
        print(f"「{s['name']}」｜{hit['series']}｜第{hit.get('leg')}棒｜这个棒次在系列里找不到")
        return
    print(f"「{s['name']}」｜{hit['series']}｜第{hit.get('leg')}棒｜状态 {lg.get('status')}｜棒会话 {lg.get('session') or '—'}")


def do_close(args):
    def fn(reg):
        k, s = find_series(reg, args.series)
        s["status"] = "closed"
        s["closed"] = now()
        for lg in s["legs"]:
            if lg.get("status") == "pending":
                lg["status"] = "cancelled"
        return s

    reg, s = update_registry(fn)
    print(f"系列「{s['name']}」已关闭；放行名单已更新")


def do_gen(args):
    con = open_db()
    info = generate_card(con, args.session, os.path.abspath(args.workspace), args.title, args.state)
    print(f"卡片：{info['path']}")
    print(f"原话 {info['msgs']} 条；挪进附录：{','.join(map(str, info['moved'])) or '无'}；卡片约 {info['tokens']} token（上限 {CARD_TOKENS}）")
    if info["skipped"]:
        print(f"当成系统插入而跳过 {len(info['skipped'])} 条（扫一眼，确认里面没有用户本人打的话）")


def do_verify(args):
    con = open_db()
    ws = os.path.abspath(args.workspace)
    try:
        problems, ok, total, tok = verify_card(con, args.session, ws)
    except SystemExit as ex:
        # v2.3：卡片被删、被别的系列的卡覆盖、没有标记 → 有检查点就给恢复命令；没有检查点（上线前交接的）没有恢复命令
        # v2.4：这也是 VERIFY FAIL、也是风险信号——统一打印（原来没有检查点时只抛一句错，不带下一步）
        hint = restore_hint(args.session, ws)
        print("VERIFY FAIL")
        print("  - " + str(ex))
        if hint:
            print("  - 【哈希不符】工作区的交接卡不是这次接力出的那一张；" + hint)
        print(RISK_HINT)
        sys.exit(1)
    problems += recover_for_card(ws)[0]
    if problems:
        print("VERIFY FAIL")
        for p in problems:
            print("  -", p)
        print(RISK_HINT)
        sys.exit(1)
    print(f"VERIFY OK｜原话 {ok}/{total} 条逐字一致｜哈希一致｜卡片约 {tok} token｜第 1~8 节齐全｜决策引用的编号都存在｜"
          + (recover_for_card(ws)[1] or "这个系列在检查点上线前交接，按旧卡片校验")
          + "｜默认不监管：直接按卡片第 3 节接着做，不用向旧棒报到；出现风险信号才按卡片第 7 节升级")
    try:   # v2.5：契约时代的接力多打印一段开工对照；打印出错不影响校验结论
        _hit = ctr_open(ws)
        if _hit:
            print(ctr_open_text(con, *_hit))
    except (OSError, KeyError, TypeError, ValueError, IndexError, AttributeError):
        pass


def do_lastmsg(args):
    con = open_db()
    rows = con.execute(
        """SELECT m.sequence, json_extract(p.data,'$.text') FROM message m JOIN part p ON p.message_id = m.id
           WHERE m.session_id = ? AND json_extract(m.data,'$.role') = 'assistant' AND json_extract(p.data,'$.type') = 'text'
           ORDER BY m.sequence DESC, p.sequence ASC""",
        (args.session,),
    ).fetchall()
    found = con.execute("SELECT COUNT(*) FROM message WHERE session_id = ?", (args.session,)).fetchone()[0]
    if not found:
        raise SystemExit(f"数据库里没有会话 {args.session}")
    groups, cur = [], None
    for seq, text in rows:
        if cur is None or cur[0] != seq:
            cur = [seq, []]
            groups.append(cur)
        if text and text.strip():
            cur[1].append(text)
    for _seq, texts in groups:
        if texts:
            out = "\n".join(reversed(texts))
            if args.chars and len(out) > args.chars:
                out = out[: args.chars] + f"\n…（共 {len(out)} 字，已截断）"
            print(out)
            return
    raise SystemExit("该会话还没有带文字的助手消息")


# ———— 钩子用的子命令（出错不出声）————


def do_hook(args):
    """接力检测（钩子用）。①身份与登记，每个会话只做一次：接力令带着待接棒的令牌 → 当场登记并告知身份；
    首条消息带的令牌已被别的会话承接 → 重复会话，叫停（只认首条用户消息里的令牌）。待接力的棒没人在占位建 → 请本会话代建（每个会话每根棒只提醒一次）。②信箱：发给本棒的未读信随时送——收件人正忙也能在下一次工具调用后拿到。"""
    marker = args.marker
    payload = "" if getattr(args, "no_stdin", False) else read_stdin()   # 被别的钩子调用时不读 stdin，绝不拖慢对方
    try:
        con = open_db()
    except SystemExit:
        return
    reg = load_reg(quiet=True)
    if not reg["series"]:
        return
    texts = []
    dup = False
    if not (marker and os.path.exists(marker)):
        has, first = first_user_message(con, args.session)
        mt = TOKEN_RE.search(first)
        tok = mt.group(1) if mt else ""
        if not leg_info(reg, args.session) and pending_legs(reg):
            update_registry(lambda r: bind_by_token(r, con, args.session, payload), quiet=True)
            reg = load_reg(quiet=True)
        info = leg_info(reg, args.session)
        if info:
            x, lg = info
            if lg.get("status") == "active" and lg["n"] >= 2 and x.get("status") == "active":
                texts.append(f"【接力·本会话身份】本会话（ID＝{args.session}）＝「{x['name']}」第{lg['n']}棒，接上一棒 "
                             f"{leg_session(x, lg['n'] - 1) or '？'}。照接力令和交接卡片继续，系列名和棒次不要改。")
        else:
            # 首条消息带的令牌已被别的会话承接 → 重复会话，叫停。只认首条用户消息里的令牌（m11 裁决①）
            hit = taken_leg(reg, con, tok, args.session)
            if hit:
                x, lg = hit
                texts.append(
                    f"【接力·重复会话，立即停手】本会话（ID＝{args.session}）首条消息带的接力令 token={tok} 对应「{x['name']}」第{lg['n']}棒，"
                    f"这根棒已由会话 {lg['session']} 承接，本会话是重复建的。立即停手：不读卡片、不校验、不调任何工具（Bash、Read、会话工具都不调）、"
                    f"不改文件、不发消息。只向用户报一行：「本会话是「{x['name']}」第{lg['n']}棒的重复会话，真棒是 {lg['session']}，已停手」，"
                    f"然后结束本回合，等旧棒或用户处理，不自己改名、归档。")
                dup = True
        if marker and (has or info):
            # 会话在库里还没有任何消息（新会话头一次钩子调用常早于消息写库）→ 这次没查到就不写标记，下一次钩子事件再查
            open(marker, "w").write(now())
    if marker and not dup:
        # 待接力的棒：没人在占位建 → 请本会话代建；每根棒对每个会话只提醒一次
        for _key, s, lg in pending_legs(reg):
            tag = f"{marker}.pend-{lg.get('token', '')}"
            if live_claim(lg) or os.path.exists(tag):
                continue
            open(tag, "w").write(now())
            texts.append(
                f"【接力待补建】「{s['name']}」第{lg['n']}棒到线后没建成（{age_of(lg.get('created_ts', 0))}，卡片 {lg.get('handoff', '')}）。"
                f"不需要用户做任何事：运行 python3 ~/.zcode/hooks/handoff_card.py build --session {args.session} --token {lg.get('token', '')}，"
                f"照脚本打印的三步做完（建会话、改名、登记），再继续手头的事。"
                f"用户这条消息明确要求在本会话里接着做这个系列 → 改用 adopt --session {args.session} --series {_key} 自己承接。")
    if os.path.exists(os.path.join(UNREAD_DIR, args.session)):
        res = update_registry(lambda r: take_unread(r, args.session), quiet=True)
        for m in (res[1] if res else []):
            how = ("→ 现在就裁决（新棒带着风险信号停手了；先处理这条，再继续手头的事）：python3 ~/.zcode/hooks/handoff_card.py rule --session "
                   f"{args.session} --id {m['id']} --verdict ok --text '一句话结论'；方向不对把 ok 换成 correct 并写逐条纠正指令。"
                   if m["kind"] == "checkin" else "→ 照裁决执行：方向正确就从停下的地方继续；方向纠正就先逐条照办。刚被中断过：读完这条，从中断处接着做，已做完的不重做。")
            texts.append(f"【接力信箱】{m['time']} ｜第{m['from_leg']}棒 → 本棒（第{m['to_leg']}棒）｜{m['kind']}｜编号 {m['id']}\n{m['text']}\n{how}")
    if texts:
        emit("\n".join(texts))


def do_checkin(args):
    """新棒遇到风险信号发升级请求（v2.4：默认不监管）：写进系列信箱，打印给旧会话的门铃原文。不阻塞、不靠对方当场收下。"""
    text = (args.text or "").strip() or read_stdin(2).strip()
    if not text:
        raise SystemExit("请用 --text 写清：已执行步骤、下一步计划（各一两句）")

    def fn(reg):
        info = leg_info(reg, args.session)
        if not info or info[0].get("status") != "active" or info[1].get("status") != "active" or info[1]["n"] < 2:
            raise SystemExit(f"会话 {args.session} 不是活动系列里承接上来的新棒，不能发升级请求")
        x, lg = info
        old = leg_session(x, lg["n"] - 1)
        if not old:
            raise SystemExit("登记簿里没有上一棒的会话ID")
        k = len([m for m in mailbox(reg, x) if m["kind"] == "checkin" and m["from_leg"] == lg["n"]])
        if k >= 2:
            raise SystemExit("升级往返已满2次（Eric 2026-11-23：最多只能两次），不得再发；按 HANDOFF.md 记录与自查继续")
        return x, lg, old, k + 1, post(reg, x, "checkin", lg["n"], lg["n"] - 1, text)

    x, lg, old, k, mid = update_registry(fn)[1]
    print(f"已写入接力信箱（{mid}）：第{k}次升级请求（上限2次；2026-12-03 起只有风险信号才发）｜「{x['name']}」第{lg['n']}棒 → 第{lg['n'] - 1}棒")
    print("① 门铃（原样用，不要改写）：SendToSession")
    print(f"   sessionId=\"{old}\"")
    print(f"   prompt=\"【接力信箱】「{x['name']}」第{lg['n']}棒发来第{k}次升级请求（风险信号，它已停手）。运行 python3 ~/.zcode/hooks/handoff_card.py inbox --session {old} 读取并裁决。\"")
    print("② 发完立即结束本回合：不做小步骤、不思考、不调用任何工具，等裁决到了再继续"
          "（尤其不要用 WaitSessions 等裁决。Eric 2026-11-30：给旧对话发完裁决就停止思考暂停，等裁决信息发来的再继续；新棒还醒着，裁决就送不进来）。本会话空闲时裁决直接开新回合。")
    print("   裁决由脚本送进本会话（钩子注入或门铃），读到后照办。SendToSession 报 sessionNotFound＝ID 抄错了，照①的原文重发。")


def do_inbox(args):
    """读发给本棒的未读信（读过即标已读），并给出下一步该运行的命令。"""
    res = update_registry(lambda r: take_unread(r, args.session), quiet=True)
    msgs = res[1] if res else []
    info = leg_info(load_reg(quiet=True), args.session)
    if not msgs:
        print("没有未读的信" if info else "本会话不是任何系列的接力棒")
        return
    x, lg = info
    for m in reversed(msgs):
        print(f"【接力信箱】{m['time']} ｜第{m['from_leg']}棒（{leg_session(x, m['from_leg'])}）→ 第{m['to_leg']}棒（本会话）｜{m['kind']}｜编号 {m['id']}")
        print(m["text"])
        if m["kind"] == "checkin":
            print(f"→ 请裁决（只输出两种之一）：方向对 → python3 ~/.zcode/hooks/handoff_card.py rule --session {args.session} --id {m['id']} "
                  f"--verdict ok --text '一句话结论'；方向不对 → 把 ok 换成 correct，--text 写逐条纠正指令（新棒必须照办）。")
        else:
            print("→ 照裁决执行：方向正确 → 从停下的地方继续；方向纠正 → 先逐条照办，可再发一次复检请求（checkin），之后继续。"
                  "把落实情况追加写到 HANDOFF.md 第 8 节。")


def last_command_id(con, sid):
    """新棒最近一条已送入的输入对应的 commandId（session_input.id 去掉 queue_ 前缀）；查不到、读不了库就返回空串。
    executionId 只能向「仍在运行的那条命令」问（WaitSessions，timeoutMs=0）——2026-11-28 实测；ListSessions 的 status 判不了忙闲。"""
    try:
        r = con.execute("SELECT id FROM session_input WHERE session_id = ? AND status = 'promoted' AND id LIKE 'queue_%' "
                        "ORDER BY rowid DESC LIMIT 1", (sid,)).fetchone()
    except (sqlite3.Error, AttributeError):
        return ""
    return r[0][6:] if r else ""

def queued_inputs(con, sid):
    """新棒此刻排队中的输入条数（session_input：delivery='queue' 且 status='admitted'，2026-11-28 实测的字样）；读不了库返回 0。
    中断前已排队的输入，中断后不自己送入；带着它的会话，新发的输入一律被拒收（heldQueueDispositionRequired）。"""
    try:
        r = con.execute("SELECT COUNT(*) FROM session_input WHERE session_id = ? AND delivery = 'queue' AND status = 'admitted'",
                        (sid,)).fetchone()
    except (sqlite3.Error, AttributeError):
        return 0
    return r[0] if r else 0


def do_rule(args):
    """旧棒裁决：写进系列信箱、机械记入卡片第 8 节，并打印中断步骤（按实测）和给新棒的门铃原文。"""
    con = None   # 只用来查新棒最近一条已送入的输入；读不了库就不中断、只发门铃
    with contextlib.suppress(SystemExit, sqlite3.Error, OSError):
        con = open_db()
    text = (args.text or "").strip()
    if not text:
        raise SystemExit("请用 --text 写裁决内容：ok 给一句话结论；correct 写逐条纠正指令")

    def fn(reg):
        info = leg_info(reg, args.session)
        if not info:
            raise SystemExit("本会话不是任何系列的接力棒")
        x, lg = info
        m = next((y for y in mailbox(reg, x) if y["id"] == args.id), None)
        if not m or m["kind"] != "checkin" or m["to_leg"] != lg["n"]:
            raise SystemExit(f"编号 {args.id} 不是发给本会话的升级请求")
        if m.get("verdict"):
            raise SystemExit(f"{args.id} 已经裁决过（{m['verdict']}），不重复裁决")
        m["verdict"] = args.verdict
        return x, lg, m, post(reg, x, "ruling", lg["n"], m["from_leg"], text, args.verdict)

    x, lg, m, mid = update_registry(fn)[1]
    verdict_cn = "方向正确" if args.verdict == "ok" else "停：方向纠正"
    card = lg.get("handoff") or ""
    if card and os.path.isfile(card):
        c = open(card, encoding="utf8").read()
        if "## 8. 接力监管记录" in c and f"<!-- ruling {mid} -->" not in c:
            open(card, "w", encoding="utf8").write(
                c.rstrip("\n") + f"\n<!-- ruling {mid} -->\n- {now()}｜{verdict_cn}｜纠正项：{'无' if args.verdict == 'ok' else text}"
                f"｜落实情况：待第{m['from_leg']}棒回报\n")
    new = leg_session(x, m["from_leg"])
    print(f"已裁决并送入信箱（{mid}）：{verdict_cn}｜「{x['name']}」第{lg['n']}棒 → 第{m['from_leg']}棒｜已记入卡片第 8 节")
    title = leg_title(x, m["from_leg"])
    held = queued_inputs(con, new)
    if held:
        # v2.2 留作兜底的说法：它此刻有排队中的输入，中断会让这些输入被扣住，之后新发的输入一律被拒收（2026-11-28 实测）→ 不中断，只发门铃
        print(f"新棒会话 {new}（标题「{title}」）有 {held} 条排队中的输入：现在中断会让它们被扣住、之后的门铃被拒收"
              "（heldQueueDispositionRequired）→ 不要中断，直接发门铃，等它这一轮结束。")
    print("① 门铃（原样用，不要改写）：SendToSession")
    print(f"   sessionId=\"{new}\"")
    print(f"   prompt=\"【接力信箱】「{x['name']}」上一棒已裁决（{verdict_cn}）。先读完裁决再继续："
          f"运行 python3 ~/.zcode/hooks/handoff_card.py inbox --session {new} 读取并照办。\"")
    print("② 看返回里的 delivery：start_now＝已开新回合（新棒发完升级请求就停，它空闲时就是这样），结束本回合；"
          "queued＝新棒没停下、还在跑：不要再中断它，也不要再发——裁决正文由钩子或到线哨兵在它下一次工具调用结束时代为投递，"
          "门铃排到它这一轮结束时送入；结束本回合；"
          "rejected＋reason=heldQueueDispositionRequired＝它带着扣住的排队输入（被中断过），本棒没有办法放出来，如实告诉用户，结束本回合。")
    print("③ 兜底（门铃还没发、又明知新棒卡在一轮长思考或长工具里、且它此刻没有排队中的输入时才用；门铃已经排上队就不用——"
          "顺序不能反：先发了门铃再去中断，排队的那条不会开跑，之后的门铃一律被拒收，2026-11-28 实测）：")
    cmd = last_command_id(con, new)
    if cmd:
        print(f"   WaitSessions（mode=\"any\"，timeoutMs=0）：operations=[{{\"sessionId\":\"{new}\",\"commandId\":\"{cmd}\"}}]"
              "（新棒最近一条已送入的输入，commandId 由脚本从用量库取）→ 看 operations 里 commandId 对上的那一条：")
        print("   running 且带 executionId → InterruptSession（sessionId＝新棒，expectedExecutionId＝返回的那个；applied＝已中断）→ 回到①发门铃。"
              "completed → 它空闲，跳过中断。返回 rejected（guard.stopTargetChanged＝它已换新一轮）→ 取新的 executionId 再中断，最多再做一次；"
              "interrupted、needs_attention、queued、没有 executionId、工具报错 → 跳过中断。")
    else:
        print("   用量库里没有新棒已送入的输入，查不到它正跑的那条命令 → 没法中断，只能发门铃。")
    print("发完门铃就结束本回合，不要用 WaitSessions 等新棒。不要用 ListSessions 判忙闲：它在新棒运行中也显示 idle、没有 executionId"
          "（③查忙闲、中断的办法是 2026-11-28 实测出来的路，平台更新后可能失效；失效时门铃照发，退回排队）。")


def root_session(con, sid):
    """子代理归到根会话（子代理套子代理一路往上；库里查不到就原样返回）。"""
    cur = sid
    for _ in range(8):
        try:
            row = con.execute("SELECT COALESCE(parent_id,'') FROM session WHERE id=?", (cur,)).fetchone()
        except Exception:
            break
        p = row[0] if row else ""
        if p and p != cur and re.fullmatch(r"[A-Za-z0-9_.-]+", p):
            cur = p
        else:
            break
    return cur


def clicked_full_access(con):
    """用量库里 Eric 点过「完全访问」的会话（session_entry 的 runtime/permission_full_access：每次点新增一行（部分事件 payload 没有 mode 字段，12-10 起不再按 payload 筛）；
    平台之后把模式退回变更前确认，这一行也还在）。没有这张表（老库、测试沙箱）→ 空集。"""
    out = set()
    try:
        rows = con.execute("SELECT session_id, data FROM session_entry WHERE type='runtime/permission_full_access'").fetchall()
    except Exception:
        return out
    # 权限线 2026-12-10：有的点击事件 payload 里没有 mode 字段，8 个会话因此漏记、被平台弹回后一直被问；
    # 改成「有 runtime/permission_full_access 行就算点过」——这一行只在点击时写，不看 payload。
    for sid, _data in rows:
        if sid:
            out.add(sid)
    return out


JARVIS_POLICY = os.path.join(os.path.expanduser("~"), ".zcode", "jarvis", "policy.json")   # 桌宠「给了吗」的权限策略


def pet_full_sessions():
    """Eric 在桌宠上点过「完全访问」的会话（policy.json 的 sessions 里值是 full 的）。第 16 棒 2026-11-30 按 Eric #27 裁定一并算成「点过」；
    读不到、格式变了 → 空集，不报错。"""
    try:
        with open(JARVIS_POLICY, encoding="utf8") as f:
            data = json.load(f)
        return {str(k) for k, v in (data.get("sessions") or {}).items() if v == "full"}
    except Exception:
        return set()


def granted_sessions(con=None):
    """Eric 点过「完全访问」的会话＝user-yolo.txt ∪ 用量库事件行 ∪ 桌宠策略里 full 的会话。传了 con 就把新查到的写进 user-yolo.txt
    （包装脚本只认这个文件：非系列的 build 会话他点过、之后模式退回了，凭这一笔照样放行）。"""
    ids = set()
    try:
        with open(GRANT_FILE, encoding="utf8") as f:
            ids.update(x.strip() for x in f if x.strip())
    except OSError:
        ids = set()
    if con is not None:
        for x in sorted((clicked_full_access(con) | pet_full_sessions()) - ids):
            remember_grant(x)
            ids.add(x)
    return ids


def remember_grant(sid):
    try:
        os.makedirs(os.path.dirname(GRANT_FILE), exist_ok=True)
        with open(GRANT_FILE, "a", encoding="utf8") as f:
            f.write(sid + "\n")
    except OSError:
        pass


def series_granted(con, s, grants=None):
    """这个系列里 Eric 点过「完全访问」没有 → 点过的那根棒 (棒次, 会话)；没有 → None。
    任一根棒的会话此刻是完全访问、或点过（user-yolo.txt、用量库事件行）就算。只升不降：升过一次系列就是 yolo，不再进这里。"""
    grants = granted_sessions() if grants is None else grants
    for lg in s["legs"]:
        x = lg.get("session")
        if x and (x in grants or session_mode(con, x) == "yolo"):
            return lg["n"], x
    return None


def upgrade_series(r, key, leg_n, sid):
    """系列升 yolo（只升不降）；这一笔记进登记簿 mode_upgraded，卡片第 5 节据此写决策。"""
    s = r["series"].get(key)
    if not s or s.get("status") != "active" or s.get("mode") == "yolo":
        return False
    s["mode_upgraded"] = {"from": s.get("mode") or "", "at": now(), "leg": leg_n, "session": sid}
    s["mode"] = "yolo"
    return True


def do_allow(args):
    """接力权限继承（v2.2，2026-11-30；Eric：「我他妈的要的效果是权限继承」「权限也遗传」）→ 工具调用放行。放行的依据三选一：
    ① 系列是 yolo（leg_inherits）；② 这个会话此刻是完全访问；③ 它记在 user-yolo.txt 或用量库里有点「完全访问」的事件行。
    系列还是 build 而里面任一根棒点过 → 当场升 yolo（只升不降），以后的棒和子代理都跟着放行。
    子代理由包装脚本换成上级会话来问，这里再一路归到根会话：上级放行＝子代理放行；不是接力棒的会话，它自己点过 → 照样放行。
    破坏性命令不放行，回「ask」要问 Eric（Eric 2026-11-30：「破坏型命令，就是破坏型的指令，还有行为都是要问我一下的，其他的无所谓。」）；
    不在放行范围里的会话也一样问，见 emit_permission。"""
    try:
        data = json.loads(read_stdin() or "{}")
    except ValueError:
        return
    if not isinstance(data, dict):
        return
    tool = str(data.get("tool_name") or "")
    tin = data.get("tool_input") if isinstance(data.get("tool_input"), dict) else {}
    # 先判是不是破坏性命令（v2.2 破坏性命令守卫，第 19 棒）：是的话，不管这个会话放不放行都要问 Eric
    dangerous = tool in ("Bash",) and is_dangerous(str(tin.get("command") or ""))
    actor = os.environ.get("HANDOFF_ACTOR") or ""
    sid = args.session or data.get("session_id") or os.environ.get("CLAUDE_SESSION_ID", "")
    if not sid:
        return
    try:
        con = open_db()
    except SystemExit:
        return
    root = root_session(con, sid)
    if root != sid:
        actor = actor or sid
        sid = root
    reg = load_reg(quiet=True)
    info = leg_info(reg, sid)
    if not info and reg["series"] and pending_legs(reg):
        update_registry(lambda r: bind_by_token(r, con, sid), quiet=True)
        info = leg_info(load_reg(quiet=True), sid)
    grants = granted_sessions(con)
    live = session_mode(con, sid) == "yolo"
    granted = sid in grants
    why = ""
    if info:
        if info[0].get("status") == "active" and info[0].get("mode") != "yolo":
            hit = series_granted(con, info[0], grants)
            if hit:
                # v2.2：系列里任一根棒点过完全访问（或此刻是完全访问）→ 当场升，只升不降；update_registry 存盘时重写放行名单
                leg_n, hit_sid = hit
                def _up(r):
                    i2 = leg_info(r, sid)
                    if i2:
                        upgrade_series(r, _series_key(r, i2[0]), leg_n, hit_sid)
                update_registry(_up, quiet=True)
                info = leg_info(load_reg(quiet=True), sid)
        s, lg = info
        if not (leg_inherits(s, lg) or live or granted):
            if not dangerous:
                return
            return emit_permission(sid, tool, tin, why, actor)   # 不放行；只因为这条是破坏性命令才回「ask」
        why = f"接力继承：系列「{s['name']}」是 yolo，第{lg['n']}棒沿用" if leg_inherits(s, lg) else \
            f"接力继承：Eric 把「{s['name']}」第{lg['n']}棒的会话切成了完全访问，照他的选择放行"
    elif not (live or granted):
        if not dangerous:
            return
        return emit_permission(sid, tool, tin, why, actor)   # 同上：不在放行范围里的会话（Eric 自己开的完全访问对话等）
    else:
        why = "接力继承：上级会话是完全访问（Eric 点的或点过；没有上级的就是它自己），子代理跟着放行"
    row = session_row(con, sid)
    try:
        stored = json.loads(row[1]).get("mode", "") if row and row[1] else ""
    except ValueError:
        stored = ""
    if live and not granted and stored == "build":   # 只记「库里是 build、被点成完全访问」的会话（这种切换会退回）；本来就是 yolo 的不用记
        remember_grant(sid)
    return emit_permission(sid, tool, tin, why, actor)


def emit_permission(sid, tool, tin, why, actor):
    """放行（allow）；这条是破坏性命令就改回「ask」，交给平台问 Eric（Eric 2026-11-30：「破坏型命令，就是破坏型的指令，还有行为都是要问我一下的，其他的无所谓。」）。
    两种都写 perm.log 留痕（零token）：谁、哪个工具、哪个决策、命令开头；子代理来的调用多记一列 actor＝子代理自己的 ID。"""
    dangerous = tool in ("Bash",) and is_dangerous(str(tin.get("command") or ""))
    decision = "ask" if dangerous else "allow"
    reason = "；".join(x for x in (why, DANGER_WHY if dangerous else "") if x)
    try:
        line = (f"{now()}\t{sid[:18]}\t{tool}\t{decision}\t"
                f"{str(tin.get('command') or tin.get('file_path') or '')[:90]}")
        if actor and actor != sid:
            line += f"\tactor={actor[:40]}"
        with open(os.path.join(os.path.dirname(REGISTRY), "perm.log"), "a", encoding="utf8") as f:
            f.write(line + "\n")
    except OSError:
        pass
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": decision,
                                             "permissionDecisionReason": reason}}, ensure_ascii=False))


def do_danger(args):
    """钩子用（给了吗权限钩子 jarvis_perm.py 调）：stdin 收命令正文，是破坏性命令就打印 dangerous，否则什么都不打印。
    不开库、不读登记簿——清单只此一份（is_dangerous），桌宠钩子和接力钩子不会走样。"""
    if is_dangerous(read_stdin() or ""):
        print("dangerous")


def do_inherit(args):
    """权限继承补齐（v2.2，第 18 棒）：Eric 在任一根棒点过「完全访问」的活动系列 → 升成 yolo（只升不降）；库里的「点过」同步进 user-yolo.txt。
    --dry-run 只打印不做。热修之前点的那些（那时还不往下传）靠这一笔补齐；之后 allow、relay 当场升，正常用不着再跑。"""
    con = open_db()
    reg = load_reg(quiet=True)
    before = granted_sessions()
    grants = granted_sessions(con)
    todo = []
    for key, s in reg["series"].items():
        if s.get("status") != "active" or s.get("mode") == "yolo":
            continue
        hit = series_granted(con, s, grants)
        if hit:
            todo.append((key, s["name"], hit))
    print(f"user-yolo.txt：共 {len(grants)} 个会话，本次新记 {len(grants - before)} 个（用量库里点过完全访问的会话）")
    if not todo:
        print("没有要升的系列：活动系列要么已是 yolo，要么 Eric 没在任何一棒点过完全访问")
        return
    for key, name, (leg_n, sid) in todo:
        print(f"{'[dry-run] ' if args.dry_run else ''}系列「{name}」：build → yolo（第 {leg_n} 棒会话 {sid} 点过完全访问）")
    if args.dry_run:
        return

    def _up(r):
        for key, name, (leg_n, sid) in todo:
            upgrade_series(r, key, leg_n, sid)
    update_registry(_up)
    print("已写登记簿并重写放行名单；这些系列现在的棒和它们的子代理，从下一次工具调用起不再问")


def main():
    ap = argparse.ArgumentParser(description="交接卡片：接力自动化 / 生成 / 校验 / 取末条消息")
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("relay"); r.add_argument("--session", required=True); r.add_argument("--workspace")
    r.add_argument("--state"); r.add_argument("--series-name", dest="series_name"); r.add_argument("--project"); r.add_argument("--title")
    a = sub.add_parser("adopt"); a.add_argument("--session", required=True); a.add_argument("--token"); a.add_argument("--series")
    b = sub.add_parser("build"); b.add_argument("--session", required=True); b.add_argument("--token"); b.add_argument("--release", action="store_true")
    h = sub.add_parser("hook"); h.add_argument("--session", required=True); h.add_argument("--marker")
    h.add_argument("--no-stdin", dest="no_stdin", action="store_true")
    k = sub.add_parser("checkin"); k.add_argument("--session", required=True); k.add_argument("--text")
    i = sub.add_parser("inbox"); i.add_argument("--session", required=True)
    u = sub.add_parser("rule"); u.add_argument("--session", required=True); u.add_argument("--id", required=True)
    u.add_argument("--verdict", required=True, choices=["ok", "correct"]); u.add_argument("--text")
    w = sub.add_parser("allow"); w.add_argument("--session")
    q = sub.add_parser("inherit"); q.add_argument("--dry-run", action="store_true")
    sub.add_parser("danger")   # 给了吗权限钩子（jarvis_perm.py）用
    c = sub.add_parser("cost"); c.add_argument("--session", required=True); c.add_argument("--remaining", type=int, default=None)
    sf = sub.add_parser("soft"); sf.add_argument("--session", required=True); sf.add_argument("--state", required=True)
    sub.add_parser("status")
    g2 = sub.add_parser("leg-info"); g2.add_argument("--session", required=True)
    x = sub.add_parser("close"); x.add_argument("--series", required=True)
    g = sub.add_parser("gen"); g.add_argument("--session", required=True); g.add_argument("--workspace", default=os.getcwd())
    g.add_argument("--title"); g.add_argument("--state")
    v = sub.add_parser("verify"); v.add_argument("--session"); v.add_argument("--workspace", default=os.getcwd())
    l = sub.add_parser("lastmsg"); l.add_argument("--session", required=True); l.add_argument("--chars", type=int, default=0)
    rs = sub.add_parser("restore"); rs.add_argument("--token", required=True); rs.add_argument("--workspace")
    args = ap.parse_args()
    if getattr(args, "session", None) and not re.fullmatch(r"[A-Za-z0-9_.-]+", args.session):
        raise SystemExit("会话 ID 含有不允许的字符")
    {"relay": do_relay, "adopt": do_adopt, "build": do_build, "hook": do_hook, "allow": do_allow, "danger": do_danger, "inherit": do_inherit, "checkin": do_checkin, "inbox": do_inbox, "rule": do_rule, "cost": do_cost, "status": do_status, "leg-info": do_leginfo,
     "close": do_close, "gen": do_gen, "verify": do_verify, "restore": do_restore, "lastmsg": do_lastmsg, "soft": do_soft}[args.cmd](args)


if __name__ == "__main__":
    main()
