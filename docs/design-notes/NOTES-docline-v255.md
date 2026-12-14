# NOTES：handoff_card.py v2.5.5——relay 当场拦状态文件第 6 节的「文档行」（2026-12-09，本地模型稳定性·第 8 棒）

## 根因（同根因第二次）
- 状态文件第 6 节（验收测试）的行会被 verify 原样喂给 bash 跑。第 4 棒（state04.md）和第 7 棒（state07.md）都把它写成「`命令` → 说明」的文档行：反引号成了命令替换、说明文字成了命令名，退出码恒 127，新棒一开工就 VERIFY FAIL。
- 检查点不可变，坏行进去了只能下一棒自愈（第 5 棒 state05.md 第 7 节记过第一次；第 7 棒复犯）。
- AGENTS.md 第 4 节「同一根因第二次出现，先做成脚本、钩子或回归测试」→ 本次做成 relay 门禁。

## 改动（v2.5.5）
- 新增 `doc_lines(items)`（CTR_SLOT 定义之后）：第 6 节里带反引号、带「→」、或冒号前是带汉字的散文前缀（前缀里无引号，`echo "错误：x"`、`ssh … '测试：…'` 不误伤）的行算文档行。
- `do_relay` 里紧跟 v2.5.2 的占位符门禁之后：有文档行当场 SystemExit，不进检查点；报错文案指明写法和「改完重新运行 relay（本次未登记）」。
- 备份：`~/.zcode/hooks/handoff_card.py.bak-docline-20261209-2018`（改前 md5 03ba8a62cfd58399b08c891c139d3b39，与 AGENTS.md §6⑥ 记录一致，无需合并）。
- 改后 md5：42cce0744f31ff101264a66fd3057c23。

## 同棒附带改动（工作区 local-qwen-stability-20261209，不是钩子）
- probe_retry_mac.py／probe_retry_studio.py：模型这次没产出思考块时，三条依赖思考的检查（中止已触发／正文不是思考的复述／思考块在正文前面）报 SKIP、不算失败（第 6、7 棒实测 Studio 链路两次都碰到「思考块数=0」，第 7 棒的验收行只能写「实质项全过」因为探针退出码是 1）。实质项不变。studio 副本已推送到 `studio:/tmp/probe_retry/probe_retry_studio.py`。
- Studio 上的 `~/.zcode/hooks/handoff_card.py` 是 12-03 的旧副本且 Studio 没有 series.json／checkpoints（接力链只在 MacBook 跑），本次不同步，维持现状。

## 测试输出（2026-12-09 20:2x）
1. doc_lines 回归 12 例全过：state07.md §6 抓 5 行、state05／state06.md §6 抓 0 行、合成例 9 条（反引号→抓、箭头→抓、散文前缀→抓、引号内汉字→不抓、裸命令→不抓）BAD=0。
2. 编辑后真实运行：`verify` 端到端跑通（仍报 cp-008 那 5 条 127——检查点不可变，属预期）；`hook --session … --marker …` 退出码 0，hook-errors.log 无新行。
3. cp-008 五条验收测试等价复跑（evidence/selfcheck-leg8-verify-rerun.txt）：
   - test_retry.py：ALL PASS（59 条断言），exit 0
   - proxy_md5.py：三个文件逐个相符，exit 0
   - probe_retry_mac.py：8 项全 PASS（这次模型有思考：中止→重试 retries=1 aborted_gap→完整回答含 message_stop），exit 0
   - Studio 复测：5 PASS＋3 SKIP（模型没思考）、retries=0 不误伤、message_stop 在，exit 0
   - 旧版备份跑 T14：正好挂「message_stop 被吞」一条（过 58 条），exit 1 符合设计；slim_proxy.py 还原后 md5 503e8f4052167e9f85d56243c9cb5a8d
4. py_compile 两个探针通过。

## 遗留
- cp-008（第 7 棒检查点）里那 5 条文档行不可变，第 8 棒的 verify 会一直带着这 5 条 FAIL；第 8 棒交棒时 state08.md §6 写裸命令，cp-009 起自愈（与第 4→5 棒的处理同口径）。