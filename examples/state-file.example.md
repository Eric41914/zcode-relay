# 训衡App·第11棒 状态文件
## 2. 已完成清单
- 开工 verify：cp-011 验收测试 9/10，唯一 FAIL＝第 39 行 terminate 退出码 3。诊断（实测两轮）：第 37 行 `simctl install` 必杀掉正在跑的 app（launch pid 5461 → install → launchctl list 无进程），app 没跑时 terminate 也 exit 3——「install→terminate」序列结构性必败，非环境过期；第 10 棒加 terminate 行后未整体跑过 verify 就 relay 冻结进 cp-011。修复落本文件第 6 行（terminate 加 `|| true` 容错，保留「launch 前保证进程已死」意图），下次 relay 自愈；本棒 verify 结果不变（检查点冻结）。
- 第 39 行修前行为核对：suite 全跑不 fail-fast，其余 9 条（含第 41 行 launch 后 terminate、两条 sleep+launch+screenshot、watch 两条）全过，两张手机截图被验收重截为带 sleep 的合格图。
## 3. 未完成与下一步
- ⓪ 进行中（Eric 12-14 晨，#29/#30）：接真实权限接口——①Apple HealthKit（苹果健康 App：睡眠/心率/训练/能量等真实数据读写授权）②佳明（Garmin Connect）③高驰（COROS）——「一键绑定」自动找到对方 App 并导全部训练数据（G3）；测量更细的表按其详细指标取数（G6）。注意：模拟器上 HealthKit 数据为空、真机才有真实数据；Garmin/COROS 无公开 iOS SDK，绑定走 URL Scheme/Universal Link 跳对方 App＋HealthKit 桥接（两家都写 HealthKit）。先探真实接口可行性再动 UI。
- ① 手机侧剩余机型（14/15/16/17Pro/Max）需要 Eric 在 Xcode GUI 下载对应旧 runtime variant（CLI 只下最新；已试 -downloadPlatform 得到的是 iPhone19-4 专属 variant）。
- ② 沿用第 9 棒：R-06 早餐午餐同 symbol（风格）；R-04 锚口径混（风格）；Watch App Group 同步模拟器不生效；U-02 watch 截图局部裁切；其他型号手机模拟器两条路等 Eric 表态（state06 §3-④）；朝向横→竖诱因未查。
- ③ 真机验证项（沿用）：G7 vision 路径（FM isAvailable 模拟器 false）、G8 真摄像头录制（stopRecording finalize 异步）、MealEntry estimateSource 老容器升级路径。
- ④ ScienceClaw 深检索再循环：点停止（button.ia-send-stop）→重发加「同一查询失败两次就跳过」尾缀（第 9 棒实测 1m14s 收敛）。
## 6. 验收测试
cd TrainLoop && xcodebuild -project TrainLoop.xcodeproj -scheme TrainLoop -destination 'platform=iOS Simulator,name=iPhone Duo' -configuration Debug build
cd TrainLoop && xcodebuild -project TrainLoop.xcodeproj -target TrainLoopWatch -sdk watchsimulator -configuration Debug build
cd TrainLoop && xcrun simctl install 8AF9F95B-B048-41B0-AF5B-E868A85C8762 ~/Library/Developer/Xcode/DerivedData/TrainLoop-byrfgprkrusdfccmqzohexmnslhs/Build/Products/Debug-iphonesimulator/TrainLoop.app
cd TrainLoop && xcrun simctl install 6F6EFE3B-B526-4A79-8DF1-2C65168D7EC9 ~/Library/Developer/Xcode/DerivedData/TrainLoop-byrfgprkrusdfccmqzohexmnslhs/Build/Products/Debug-watchsimulator/TrainLoopWatch.app
cd TrainLoop && xcrun simctl terminate 8AF9F95B-B048-41B0-AF5B-E868A85C8762 com.trainloop.app || true
cd TrainLoop && xcrun simctl launch 8AF9F95B-B048-41B0-AF5B-E868A85C8762 com.trainloop.app -TLTab training -TLSessionEditor -TLScroll video -TLKeyMetrics track.s400 && sleep 7 && xcrun simctl io 8AF9F95B-B048-41B0-AF5B-E868A85C8762 screenshot --display=1 shots/session-editor-leg9.png
cd TrainLoop && xcrun simctl terminate 8AF9F95B-B048-41B0-AF5B-E868A85C8762 com.trainloop.app
cd TrainLoop && xcrun simctl launch 8AF9F95B-B048-41B0-AF5B-E868A85C8762 com.trainloop.app -TLTab nutrition -TLMealEditor -TLScroll macros && sleep 6 && xcrun simctl io 8AF9F95B-B048-41B0-AF5B-E868A85C8762 screenshot --display=1 shots/nutrition-leg9.png
cd TrainLoop && xcrun simctl launch 6F6EFE3B-B526-4A79-8DF1-2C65168D7EC9 com.trainloop.app.watch
cd TrainLoop && xcrun simctl io 6F6EFE3B-B526-4A79-8DF1-2C65168D7EC9 screenshot shots/watch-home-leg10.png
## 7. 路上的坑（本棒新增，沿用第 10 棒 5 条）
- `simctl install` 会杀掉目标模拟器上正在跑的 app（实测 pid 5461 装完即消失）；因此「install→terminate」里的 terminate 必 exit 3（found nothing to terminate），第 10 棒加 terminate 行的验收序列结构性必败。第 11 棒修：terminate 加 `|| true` 容错（install 已保证进程死，terminate 只是双保险）。第 41 行那种「launch 后 terminate」不受影响（app 在跑、exit 0）。
- （沿用第 10 棒）verify 真跑第 6 节验收命令，launch 后立即 screenshot 会把 shots/ 下截图覆盖成未渲染坏图；验收命令必须自带 sleep（实测 sleep 4 冷启动不稳、sleep 7 稳）且 launch 前先 terminate——app 已运行时 simctl launch 不重启进程、参数不生效。
- （沿用第 10 棒）console-pty 作为验收测试必超时（300 秒上限；--console-pty 前台挂住不退出是命令形态特征，非故障）；已改普通 launch。
- （沿用第 10 棒）锁屏＝CGWindowList 只剩 Window Server Display Shield＋loginwindow，所有 app 窗口列不出（含 DeviceHub／模拟器）——解锁后 CGWindowList 才可用。
- （沿用第 10 棒）升级链路实测：门铃 sessionNotFound→OpenSession 旧会话→原样重发成功（卡片第 6 节流程有效）；升级信里同时报不占用裁决的事项旧棒也会在裁决里一并回应。
- （沿用第 10 棒）is_system 漏滤形态：会话恢复时注入的「The following MCP servers are still connecting…」被抽成用户原话——SYSTEM_PATTERNS 没这个模式；各棒 NOCHANGE 覆盖即可，治本要改 handoff_card.py 的 is_system（动钩子前比线上 md5、走 config-validation）。
## 8. 已知风险
- 模拟器 FM isAvailable=false→G7「照片识别」主路径留真机（沿用）。
- G8 真机录制路径未在真机验过（沿用）。
- 模拟器上 HealthKit 数据为空、真机才有真实数据（沿用⓪注意事项）；Garmin/COROS 无公开 iOS SDK，绑定可行性以 URL Scheme/Universal Link＋HealthKit 桥接为准，先探再动 UI。
- 第 11 棒 verify 的验收测试 FAIL（第 39 行）＝检查点冻结的旧序列，本棒修不了、修复已落第 6 节等下次 relay 自愈（第 8 棒同型先例）。
- 本棒审核口径＝E31（Eric 12-14 #30「先接力然后派本地模型继续」）：建棒与派发回本地模型，审核随 qa-reviewer（本地）。
## 9. 契约修订
### E29 AMEND C3
引文：不要使用本地模型，先全部使用glm5.3 flash
正文：C3 改为：本系列派发（建棒与审核）一律用 GLM 5.3 Flash，不派本地模型；Eric 届时点名其他口径按当次指令优先。
依据：#24
### E31 AMEND C3
引文：先接力然后派本地模型继续
正文：C3 再改：本系列建棒与派发改回本地模型（Eric 12-14 当次指令，取代 E29 的 GLM 5.3 Flash 口径）；审核派发口径随建棒口径走。
依据：#30
### E32 NOCHANGE
覆盖：#25 #26 #27 #28 #29
正文：#25「继续」＝催促；#26＝要求复述拆解列计划（已执行）；#27＝专业性数据先问 ScienceClaw（已执行，Pro＋深度推理）；#28「[Truncated: PARTIAL view…」＝系统注入截断通知非 Eric 原话（is_system 第二个漏滤形态）；#29＝新任务 HealthKit/佳明/高驰接口（进第 3 节⓪）。均不改契约。
### E30 NOCHANGE
覆盖：#22 #23
正文：#22「继续」＝旧会话侧催促（E28 同口径）；#23「The following MCP servers are still connecting…」＝系统注入的 MCP 连接通知、非 Eric 原话（is_system 漏滤，见第 7 节坑），均不改契约。
