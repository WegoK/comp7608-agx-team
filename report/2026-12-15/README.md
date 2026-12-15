# 第 27 组课程报告交接

[**下载可编辑的 Word 稿**](COMP7608A_Team27_AGX_Report.docx?raw=true) · [**在线阅读 PDF**](COMP7608A_Team27_AGX_Report.pdf)

两份文件是同一版英文报告，覆盖 Tactical FPS 和 Formula Racing。请以 Word 稿继续编辑。PDF 可用来核对图表和分页。

## 合稿时需要核对的内容

- 第 7 页的正式成绩来自 Wego 账号，版本对比包含 110 场 FPS 和 218 场赛车。数据截至北京时间 2026 年 12 月 15 日 12:28。两项各另有 19 场未核实版本，只计入账号走势。结赛后请单独补上课程最终排名。
- 第 8 页的 Molo 视角和 Highland 换胎属于离线实验。回放里的首次可见、模拟中的换胎完成时间不能直接当作实战胜率或排名。
- 第 9 页写了 AI 使用和分支协作过程。四位成员的个人贡献仍待按各自的提交、实验和讨论记录补充。报告尚未提交到课程平台。

## 正式代码和实验依据

| 报告位置 | 可核对的材料 |
|---|---|
| 第 2–4 页 · FPS | [完整源码](../../strategies/fps/) · [入口测试](../../experiments/R38/fps/entry_checks.json) · [R37 配对赛](../../experiments/R38/fps/r37_matches.json) · [R38 配对赛](../../experiments/R38/fps/r38_matches.json) · [Nevaio 对照](../../experiments/R38/fps/r38_nevaio.json) |
| 第 5–6 页 · 赛车 | [完整源码和权重](../../strategies/racing/) · [v5 起步](../../experiments/R35/racing/opening_v5.json) · [v6 起步](../../experiments/R35/racing/opening_candidate.json) · [整包复测](../../experiments/R35/racing/zip_replay_check.json) |
| 第 8 页 · 离线实验 | [Molo 补丁](../../experiments/2026-12-14-offline/Molo.patch) · [Highland 补丁](../../experiments/2026-12-14-offline/Highland.patch) · [回放和模拟结果](../../experiments/2026-12-14-offline/results.json) |
| 第 9 页 · AGX 记录 | [FPS R38 / v15](../../releases/competition/fps/v15/release.json) · [Racing R35 / v6](../../releases/competition/racing/v6/release.json) |

报告脚注另含 14 个 AGX 对局链接和 2 个 GitHub 协作记录。上表中的本地对照数据用于说明开发过程。

## 版本核验

12 月 11 日的两个原始参赛包保留在下列目录。源码从包中逐文件提取。FPS 发布记录的 archive 字段已改为本分支中的相对路径。赛车记录中的 git_sha 指向原开发提交。

| 项目 | 原始参赛包 | SHA-256 前 12 位 |
|---|---|---|
| FPS | [FPS_R38.zip](../../releases/competition/fps/v15/FPS_R38.zip) | `e31152ae2cc7` |
| 赛车 | [RACING_R35.zip](../../releases/competition/racing/v6/RACING_R35.zip) | `101d941418fc` |

可在仓库根目录运行 `python3 scripts/check.py` 做结构检查。它只检查原始资料、入口、Python 语法和配置。两个离线补丁的文件路径已对应本分支的源码目录，未应用到正式代码。
