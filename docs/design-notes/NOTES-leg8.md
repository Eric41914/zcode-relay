# 第 8 棒留下的现场（2026-11-28，会话 sess_51bde8ad-1023-4e46-a565-16ada556c84d）

## 一、改了 test_v21.py 什么
- T9：rule 的断言换成新打印；①里的 commandId 是测试自己从用量库取第 3 棒最近一条已送入的输入来比的；checkin 打印加了暂停点断言。
- 新增 T13 放行名单、T14 rule 查不到命令（库里没有这个会话、把 HOME 换掉使库读不了两种）、T15 比账重算（两个数自己从用量库算，并断言按旧的「裁决 1 个请求」算会得到别的数）。
- T6 加暂停点断言（首消息第 3 条、卡片第 7 节①②）。
- T12：第 3 棒的卡从 接力自动化/.handoff-archive/HANDOFF.20261127-162157.md 拷进临时目录再校验（线上那份每换一棒就换；第 7 棒卡片里写成了 work/.handoff-archive，实际在 work 的上一级）。第一项按版本区分：不带日期头→仍通过；带日期头→不过，是 1.9 的已知影响。改这一处的脚本是 patch_test_t12.py。
- 第 7 棒笔记第三节「relay --session L1 后名单含 L1」与口径表「第 2 棒起」不一致：leg_inherits 对 n<2 直接返回 False，首棒是用户自己开的会话（用量库里模式是 yolo），不需要放行。测试按口径表写，代码没动。

## 二、怎么跑
- 不带日期头：在 scratch/v21 下 python3 test_v21.py handoff_card.py.date。
- 带日期头：把 handoff_card.py.date 拷成 dated-run/handoff_card.py，连同 session_limit_check.sh、test_v21.py 放进 scratch/v21/dated-run 再跑（不带参数）。别放 /var/folders 下跑：项目根匹配用 realpath、/var 是符号链接，T3、T7c 可能假失败（推断，没实测）。
- 本次结果：test.leg8.out（不带日期头）、dated-run.out（带日期头）。

## 三、上线脚本
deploy_leg8.sh。闸门依次是：线上 md5 未变；从基线重打（带日期头）与测过的 handoff_card.py.date 的 md5 一致；Muse 第 2 棒已开工；没有「卡片里带日期提示」的待接力棒或 5 分钟内刚开工的棒；两个版本各整套测试全过。然后备份、替换、status、重写放行名单、写状态文件、relay。任何一道闸门不过就停在替换之前。
回退：把 ~/.zcode/hooks/handoff_card.py.bak-<时间戳> 拷回 ~/.zcode/hooks/handoff_card.py；下一次写登记簿时放行名单按旧判断重算。

## 四、踩过的坑
- 用行号当锚点改文件的脚本把起始行数错了一行，断言拦住了，但白跑了一遍测试。改文件用 Edit 工具。
- 第一次上线尝试被自己的闸门拦下：带日期头的版本在夹具里按「旧卡片仍通过」断言，必然失败。是夹具问题，不是产品问题。
- 第二次被竞态闸门拦下：iCloud转T9 第 5 棒正待接力。闸门随后收窄成只在那张卡里带日期提示时才拦。
- 第三次又被拦：iCloud转T9 第 5 棒已开工不到 5 分钟，它要校验的卡里带日期提示（这个系列的第 1 棒会话跨了午夜）。结论：今天接力频繁，日期头有实在的竞态风险，这次不上，只上不带日期头的版本。deploy_leg8.sh（带日期头的闸门版）留着以后上 1.9 时用；本次实际跑的是 deploy_leg8_plain.sh。
- deploy_leg8_plain.sh 在替换完成之后那一行崩了（macOS 自带的 /bin/sh 3.2 解析带中文脚本里的 $(...) 出错，变量没赋上，set -u 当成致命错误）。替换和备份已完成；status、重写放行名单、记上线经过、写状态文件、relay 是随后在 Bash 工具里手工补做的。以后带中文的脚本不要用 /bin/sh 跑。
- 上一棒状态文件在 work/ 下（scratch/v21 的上两级），不是 scratch/ 下。
