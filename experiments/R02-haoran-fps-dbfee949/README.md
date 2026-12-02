# FPS v6 · Nevaio 对局复盘

2026-12-02（北京时间）。[20:18 对局 dbfee949](https://agx.cool/#/matches/dbfee949-77ff-4458-978a-03f60c45fba1) 在 Nevaio（`nevaio-r3-v54`）进行，平台个人面板显示当前发布 v6。本场本人为 8 号席位，所在队 5:13 落败，个人 12 击杀、16 次阵亡，排位分变化 −50。后续本人完整训练日志确认包指纹 `e839b6f6efc8…`，源码 `596c5387f21d8fbb6ee42a34b36a318652db9f40`。35,401 次动作全部重现，故障为 0；详见 [review.json](review.json)。

使用回放比分、[公开事件](https://agx.cool/api/v1/python-submissions/recordings/dbfee949-77ff-4458-978a-03f60c45fba1/events) 和[公开场景](https://agx.cool/api/v1/python-submissions/recordings/dbfee949-77ff-4458-978a-03f60c45fba1/static) 核对。个人成功购买护甲 13 次、头盔 9 次、AK47 9 次、M4A1 3 次、拆包器 3 次。这些计数不包含被拒绝的购买请求。

两次进攻超时分别在第 1、10 回合。第 1 回合本人开局早早阵亡，队友掉包后约 56.65 秒才由另一名队友捡回，随后再次掉包。第 10 回合本人完成 3 次击杀且未阵亡，公开事件没有下包尝试；本队在最后一次击杀后又过约 64.65 秒才超时。需要本人决策观察及同回合回放位置区分队伍携包、卡路、目标选择等原因。基于这些公开事件尚无法确定本地策略应改的分支，本次只记录复盘，无 FPS 候选、提交或验证。


后续合法观察诊断：第10回合本人到达 B 点后停留，炸弹仍由6号席位（零起算）远处携带；不能将该超时全归为本人卡路。第17、18回合本人防守出生点附近出现连续移动请求但位置进展很小；Nevaio防守在 `Candidate.move` 直接调用 `Player.move`，跳过已有导航恢复。下一项候选见 [Nevaio防守恢复](../R02-haoran-fps-nevaio-recovery/README.md)。
