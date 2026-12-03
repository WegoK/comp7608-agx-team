# Racing 候选：Highland 湿地后续圈发夹弯转向

2026-12-03（北京时间），长期分支 `codex/haoran-racing`。对照为最新源码 `80fe521dcf84817eca6adcb4af036175737aef8b`（已记录平台v9）；保留其高湿Crossover起步保护。用户新日志实际为更早的 `da1bb61e97f1`；两版在本场输入动作完全相同，详见 [本场复盘](../R02-haoran-racing-90f3e165/README.md)。

## 实现和取舍

仅在 `strategies/racing/preview_driver.py` 扩展既有Highland发夹弯近距离转向修正：正赛湿度至少0.50时，后续圈也在170–275米范围使用历史已观测、约5米前方曲率，代替直接前看15米曲率。首圈原逻辑保持，排位与干地后续圈保持。仍使用原转向限幅与变化速率限制，故窗口退出后可能短暂保留转向差异。速度规划仍读完整预瞄，未增加目标速度、减少刹车或改车流保护。Parkland、Crossover、车辆设计、轮胎选择、进站和ERS逻辑保持。

它针对发夹弯提前转向及反向修正的具体问题，不是全程湿地模型升级。新车迹、碰撞和单圈收益需平台实战验证；未假定本场软胎打滑都能靠此修正消除。

## 检查与阶段

`python3 scripts/evaluate_highland_wet_hairpin.py --log C:/Users/kevin/Downloads/training-90f3e165-174a-4997-a2d4-74d499ddfb54.jsonl --output experiments/R02-haoran-highland-wet-hairpin/offline-checks.json`

[offline-checks.json](offline-checks.json)：7项发夹弯/范围检查、原v9的12项湿地起步保护检查通过。27,330条历史本人观察中冻结动作全重现；候选495条动作不同，全为第2–4圈Highland湿地发夹弯附近的转向，其他字段全部相同。每圈分别167/166/162条变化。这不是新轨迹模拟，不推算脱困、圈速或名次提升。

项目基础检查与固定源码打包待补；独立人工审阅待进行，平台验证、激活及候选实战未执行。用户提供比赛与改版授权；Codex分析、实现、执行检查、出包并维护记录。不自动发布AGX。

## 上传包

源码 `43e578a8c1b8ae88e00fe08187f7c5a79259b911`，指纹 `ce5f2ce19efa8fcc82913154351296322cc5616d4232ceb39f9f6a18a713f347`，[ZIP](../../releases/personal/haoran/racing/43e578a8c1b8/racing-43e578a8c1b8.zip)。清洁LF检出运行规定的 `python3 scripts/check.py` 和 `python3 scripts/package.py racing` 通过；ZIP五文件CRC与逐字节源码核验通过；直接执行包中预瞄策略的7项发夹弯与12项v9保护检查通过。预瞄代码哈希匹配完整历史输入检查版本。基础检查不等于官方游戏环境测试；平台验证/激活/新候选实战仍未执行。

## 2026-12-03 平台回执与回放

已核对 v10 已通过平台验证并生效，页面显示于 2026/12/3 00:48:14 上传，指纹 `ce5f2ce19efa` 与归档 ZIP 匹配。见[回执摘要](platform-receipt.json)。

比赛面板最新显示 Crossover [cfb6d73a](https://agx.cool/#/matches/cfb6d73a-dbc7-42d4-90c7-381a22a1165b) 第 7 名。公开记录中正赛天气事件湿度 0.800069–0.999972。按完整公开车辆配置唯一匹配到 1 号车；该车在约 2773 米及 2766 米两次出界，后一次随后因受损退赛（日志 lap=3，零起算）。这是 Crossover，不能用来判断本候选的 Highland 湿地发夹弯改动。重复出界位置是下一轮复盘线索，待本人决策日志确认原因；未核实该局冻结包。本轮未重复提交或改策略。
