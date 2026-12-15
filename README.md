# COMP7608A · 第 27 组 · Wego 的策略和报告

[**报告交接说明**](report/2026-12-15/README.md) · [**Word 编辑稿**](report/2026-12-15/COMP7608A_Team27_AGX_Report.docx) · [**PDF 阅读版**](report/2026-12-15/COMP7608A_Team27_AGX_Report.pdf)

这份分支对应报告中的两项正式版本。下方 11 月材料保留作历史参考。

| 项目 | 完整源码 | 原始参赛包 | 验证记录 |
|---|---|---|---|
| Tactical FPS R38 · v15 | [40 个 Python 文件](strategies/fps/) | [FPS_R38.zip](releases/competition/fps/v15/FPS_R38.zip) | [五图测试](experiments/R38/fps/entry_checks.json) |
| Formula Racing R35 · v6 | [控制器、车设与权重](strategies/racing/) | [RACING_R35.zip](releases/competition/racing/v6/RACING_R35.zip) | [八组复测](experiments/R35/racing/zip_replay_check.json) |

12 月 14 日的 [Molo 和 Highland 补丁](experiments/2026-12-14-offline/) 保留在实验目录，未合入上面的参赛版本。

## 11 月 20 日交接记录

四人小组，每四天一轮策略实验。下表为 2026 年 11 月 20 日交接的版本。

| 比赛 | 继续开发 | 正式参赛包 | 问题、改动与结果 |
|---|---|---|---|
| FPS | [R08 源码](https://github.com/WegoK/comp7608-agx-team/tree/codex/r01-local-evaluation/strategies/fps/) | [v5 · FPS_R08.zip](https://github.com/WegoK/comp7608-agx-team/blob/6d73ed44f312c879d21406b5b08bdd74aa932253/releases/competition/fps/v5/FPS_R08.zip) | [逐版对照](https://github.com/WegoK/comp7608-agx-team/blob/codex/r01-local-evaluation/releases/FPS版本.md) |
| 赛车 | [R07 源码](https://github.com/WegoK/comp7608-agx-team/tree/codex/r01-local-evaluation/strategies/racing/) | [v3 · RACING_R07.zip](https://github.com/WegoK/comp7608-agx-team/blob/6d73ed44f312c879d21406b5b08bdd74aa932253/releases/competition/racing/v3/RACING_R07.zip) | [逐版对照](https://github.com/WegoK/comp7608-agx-team/blob/codex/r01-local-evaluation/releases/赛车版本.md) |

本轮源码在[交接分支](https://github.com/WegoK/comp7608-agx-team/tree/codex/r01-local-evaluation)，由 [PR #1](https://github.com/WegoK/comp7608-agx-team/pull/1) 审阅。接手时从该分支创建个人分支。

## 做一轮实验

1. 从对应比赛的源码建立个人分支，选一个问题，填写[实验记录](https://github.com/WegoK/comp7608-agx-team/blob/codex/r01-local-evaluation/experiments/TEMPLATE.md)。
2. 对照[本地历史策略](https://github.com/WegoK/comp7608-agx-team/tree/codex/r01-local-evaluation/strategies/local/)测试改动，记录同条件下的差值。正式上场后，把赛果补到对应的版本记录。
3. 把结论写入[小组报告](https://github.com/WegoK/comp7608-agx-team/blob/codex/r01-local-evaluation/report/REPORT.md)，提交合并请求，请另一位组员审阅。

[分工与轮次](docs/TEAM_AND_SCHEDULE.md) · [分支协作](docs/WORKFLOW.md) · [检查与打包](docs/RELEASE.md) · [老师的作业说明与示例](sources/README.md)
