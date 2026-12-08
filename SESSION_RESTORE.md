# SESSION_RESTORE — 会话还原（进行中 · 不归档）

> 还原自会话 `E:\workbuddy\2026-12-08-19-17-51`（2026-12-08 19:17–21:13，嘉立创EDA 赛事项目主会话）
> 续作会话 `E:\workbuddy\2026-12-08-21-28-10`（21:28–21:36，归档位置核查 + 一致性收尾）
> 状态：**活跃开发中，不归档**。GitHub 仓库 `archived=false`，项目保持可继续修改。
> 用途：新会话加载本文件即可接上全部上下文，无需重读聊天记录。

---

## 1. 一句话背景

嘉立创EDA「AI 驱动硬件开发工具生态热身赛」**AI Agent 赛道**参赛作品：
NILM 电流采集板「许愿式设计 + 领域契约自检」闭环 Skill —— AI 用 EDA CLI 画完板后，本工具在交付前做一道确定性门禁，拦住 ERC/DRC 全绿但上电翻车的领域陷阱（互感器隔离、抗混叠 RC、开尔文采样、幻觉引脚、去耦、DNP 暗桥）。

## 2. 赛事硬约束（主会话研读所得）

| 项 | 要求 |
| --- | --- |
| 实质接入 | 两赛道均须真实接入 CLI 或 `.eprj3`；Agent 赛道须接模型 |
| 开源交付 | GitHub **公开仓库** + 中文 README + **目标验收表** + ≥3 个可运行测试案例 + 演示视频 |
| 开发记录 | 从启动阶段开始的**连续**记录，不得临近截止一次性上传 |
| 截止 | 2027-02-12；评分权重官方**尚未公布** |

## 3. 选题决策

- 用户选定**方案 A（推荐）**：AI Agent 赛道 + NILM 契约自检。
- 理由：贴合本人 NILM / ESP32-S3 研究方向，领域知识构成壁垒，竞品撞车风险低。
- 曾发现未登录 EDA 账号时云端 `createProject` 报 `username undefined` → 架构改走「离线 `.eprj3` 解析 + 已打开工程网表读取」双路径；**晚间登录后确认该报错纯属未登录**，云端链路全部实测成功。

## 4. 完整时间线（还原对话脉络）

| 时间 | 阶段 | 关键动作与产出 |
| --- | --- | --- |
| 19:17–19:34 | 立项 | 研读赛事原文+两篇官方补充；环境实测（Node 22 / Python 3.13 / Git 2.55 / lceda-pro 4.1.105，`doctor connected:true`）；git init + 首版提交 `de61c06` |
| 19:34–20:08 | 实现 | `lceda_nilm/` 包（model / rules / datasource / cli / report / `__main__`），6 条确定性规则；3 类 fixture + 7 个 unittest；修复 R1 规则缺陷；交付 SKILL.md / README.md / docs / references |
| 20:08–20:34 | 验证+视频 | 7/7 测试通过、20 次连跑哈希一致、JSON/MD/HTML 三格式报告；`demo/demo.mp4`（110 秒 / 1280×720 / 6 场景）、`demo/cockpit.html`、`scripts/recorder.py` + `record_demo.py`，提交 `09e1e75` |
| 20:34–20:50 | 开源交付 | 创建公开仓库 `KERWINwzd/lceda-nilm-agent`；git push 走代理失败，改用 GitHub Contents API 逐文件 base64 上传 25 个文件（含 867KB 视频），提交 `7247221` |
| 21:00–21:04 | 原理图+真 bug | 导出 `demo/NILM_schematic_P1.pdf`（SVG→Edge headless→PDF）；**修复真 bug**：真实 JLCEDA 网表 `components` 是 dict、引脚在 `pinInfoMap[].net`，原解析器假设数组导致读到 0，兼容后新增 TestRealJLCEDAFormat（9 个测试全过），提交 `aac5f1f` |
| 21:04–21:12 | 修正到全绿 | R4 属契约问题 → 新增 `examples/nilm-contract.json`（ESP32-S3 真实 41 脚白名单）；R5 属工程问题 → C3 移到空旷坐标 (500,60) 并补 3V3/GND 网络标签形成真实对地去耦；最终 6/6 PASS、退出码 0，新增 TestRealProjectGreen（10 个测试全过），提交 `bed35ad` |
| 21:28–21:36 | 归档位置核查+一致性收尾 | 定位「嘉立创归档在哪」；核验 10/10 测试、本地与远端逐文件比对；补跟踪 `demo/cockpit.html`（`.gitignore` 放行）提交 `b908562`；同步 `.gitignore` 到远端 `main`；本地分支 `master` → `main` |
| 21:36 | **会话还原** | 生成本文件，项目状态恢复为「进行中 · 不归档」 |

## 5. 当前状态（2026-12-08 21:36 核验）

- 项目路径：`E:\workbuddy\2026-12-08-19-17-51\lceda-nilm-agent\`
- 公开仓库：https://github.com/KERWINwzd/lceda-nilm-agent （默认分支 `main`，`archived=false`，`private=false`）
- git：工作区干净，分支 `main`，共 6 次提交（最新 `b908562`）
- 测试：`python -m unittest discover -s tests -v` → **10/10 OK**；真实工程 6/6 规则全绿、退出码 0
- 一致性：本地与 GitHub 文件集合**无缺失、无多出**；`demo/real_netlist.json` 与 `tests/fixtures/real_netlist.json` 的 blob sha 差异仅因 Windows CRLF 归一化为 LF，**字节内容已验证完全相同**
- 主要交付物：`SKILL.md`、`README.md`、`docs/ACCEPTANCE.md`（A1–A14 全 ✅）、`docs/DEVLOG.md`、`docs/DEMO_SCRIPT.md`、`demo/demo.mp4`、`demo/NILM_schematic_P1.pdf` / `.png` / `SCH_*.svg`、`demo/real_netlist.json`、`examples/nilm-contract.json`、`references/`（CLI 配方 + NILM 设计规范）、`tests/`（10 测试 + 5 fixture）、`scripts/`（录制工具链）

## 6. 环境与关键命令

```bash
cd E:/workbuddy/2026-12-08-19-17-51/lceda-nilm-agent

python -m lceda_nilm doctor                      # 确认 CLI 端点（需先启动 EDA 专业版）
python -m lceda_nilm init --out hardware-contract.json
python -m lceda_nilm netlist --out netlist.json  # 读取真实 JLCEDA 网表
python -m lceda_nilm check netlist.json --contract hardware-contract.json --format md
python -m unittest discover -s tests -v         # 全量测试
```

- 真实接入：`lceda-pro invoke --code "eda.sch_Netlist.getNetlist('JLCEDA')"`；离线复现：`python -m lceda_nilm check <.eprj3目录>`
- 可用 API：`DMT_Project.createProject` / `SCH_Netlist.getNetlist` / `SCH_Drc.check` / `SCH_SourcePrimitive{Component,Wire,Attribute}.add` / `addNetLabel` / `SCH_ManufactureData.get{Png,Svg}File` / `SYS_FileManager.getDocumentSource`
- 提交身份（本机无全局 git 身份）：`git -c user.name="NILM-Agent" -c user.email="nilm@example.com" commit -m "..."`
- 同步 GitHub（本机 git push 走代理不通）：`gh api repos/KERWINwzd/lceda-nilm-agent/contents/<path> -X PUT --input <json>`，json 含 `message` / `content`(base64) / `sha`(更新时) / `branch:"main"`

## 7. 踩过的坑（可直接复用）

1. git over HTTPS 在本机代理下失败（schannel / 502 / HTTP2 framing）→ 一律用 `gh api` Contents API；**branch 必须是 `main`**（远端默认分支），写 master 会 404。
2. 真实 JLCEDA 网表 `components` 是 dict（key=uniqueId），引脚在 `pinInfoMap[].net`，不是数组。
3. 网络标签必须落在引脚精确逻辑坐标上，坐标冲突时会被导线吸收；导线 `add` 必须用正交折线，斜线报 `WIRE_GEOMETRY_INVALID`。
4. 录屏：抓屏用单线程流式写（子线程+队列丢帧）；Edge 用独立 `user-data-dir` + `--disable-sync --disable-extensions`；录制期间不调用抢焦点工具；按真实抓屏耗时 `setpts` 校正否则视频快进。
5. `cairosvg` 在 Windows 缺 cairo DLL 不可用 → SVG 转 PDF 用 Edge `--headless --print-to-pdf`。
6. `.gitignore` 里 `*.html` 会误伤 `demo/cockpit.html`，已加 `!demo/cockpit.html` 放行。

## 8. 「嘉立创归档」在哪找（21:28 会话结论）

| 场景 | 位置 |
| --- | --- |
| EDA 云端归档工程 | 用户中心 → 左侧「归档工程」；归档后**不显示**在「所有工程」「我创建的」和编辑器里；解档：进入工程 > 设置 > 高级设置 > 解档工程 |
| 本机工程/备份 | `C:\Users\50433\Documents\LCEDA-Pro\`（`projects` 本地工程、`online-projects-backup` 云端工程历史版本 zip） |
| 桌面资料归档 | `E:\Desktop\嘉立创\`（Gerber zip、教程大师篇 `.epro` 工程、PPT、数据手册） |
| 本项目交付 | 本地项目目录 + 公开仓库（见第 5 节） |

> 本项目的 NILM 工程是**云端工程**，本地 `LCEDA-Pro\projects` 为空，所以要在 EDA 用户中心找。

## 9. 开放项（不归档，继续做）

- [ ] **官方评分权重公布后**调整规则优先级与文档（`DEVLOG.md` 遗留项，依赖外部信息，暂不可执行）
- [ ] 可选：真人出镜解说视频补录（现为自动化驾驶舱录屏，内容基于真实 CLI 运行结果）
- [ ] 可选：把云端 NILM 工程导出归档到本地 `LCEDA-Pro\projects`，便于离线复现 `.eprj3` 路径
- [ ] 可选：按赛事后续通知补充报名/提交材料

## 10. 继续工作的入口

1. 加载本文件 + `README.md` + `docs/ACCEPTANCE.md`（验收项）+ `docs/DEVLOG.md`（连续记录）。
2. 跑一次 `python -m unittest discover -s tests -v` 确认基线 10/10。
3. 改动后务必同步 GitHub（第 6 节命令），保持「连续开发记录」与本地/远端一致。
4. 状态口径：**项目进行中、不归档**；仓库 `archived` 保持 `false`。

---

*本文件由 21:36 会话还原生成，是活文件；每次实质推进后请更新第 4、5、9 节。*
