# 开发日志（连续记录，赛事要求）

> 赛事要求：保留从启动阶段开始的真实、连续开发记录，不得临近截止一次性上传。

## 2026-12-08 — 立项与首版

**阶段 1：赛事研读与选题**
- 完整阅读赛事原文与两篇官方补充报道，梳理硬约束（真实接入/开源交付/3测试案例/连续记录）。
- 探查本机环境：Node 22 / Python 3.13 / lceda-pro 4.1.105 全部就绪。
- 选题决策：AI Agent 赛道，NILM 电流采集板「许愿式设计 + 领域契约自检」闭环 Skill。理由：与本人 NILM 研究方向契合，领域知识构成壁垒，竞品撞车风险低。

**阶段 2：可行性验证**
- `lceda-pro doctor` 实测 connected:true，端点连通。
- `doc api` 确认 createProject / getNetlist / Drc.check / Component.add / getDocumentSource 等 API 齐全。
- 发现：本机 EDA 未登录账号，云端 createProject 报 username undefined → 决策走离线 .eprj3 解析 + 已打开工程网表读取双路径，不依赖登录。

**阶段 3：实现**
- 建立 Python 包 lceda_nilm：model（IR）/ rules（6 条领域规则）/ datasource（3 种数据源）/ cli（真实 CLI 接入）/ report（三种报告）/ __main__（5 个子命令）。
- 编写 3 类 fixture + 7 个 unittest。
- 修复 R1 规则缺陷（原仅在 CT/ADC 同名网络时触发，改为检查 CT 二次侧网络是否带保护器件）。

**阶段 4：验证**
- 7/7 单元测试通过。
- CLI doctor 真实接入通过；合规工程退出 0，违规工程退出 1 并给出 3 条精确违规。
- 确定性测试：20 次连跑报告哈希一致。

**阶段 5：交付材料**
- SKILL.md / README.md / 验收表 / 演示脚本 / CLI 配方 / 设计规范 / 本日志。

## 2026-12-08（晚）— 登录后链路验证 + 演示视频录制

**阶段 6：登录账号后验证完整"从零建工程"链路**
- 登录 EDA 账号后，`createProject` 成功（uuid d04c8af9...），确认之前 username undefined 是未登录所致。
- `openProject` + `waitForReady` 后工程状态 ready；`createBoard` / `createSchematic` / `createSchematicPage` 全部成功（Board1 / Schematic1 / P1）。
- `lib_Device.search('0402')` 返回 3 个真实器件（含立创 C9900015844）；`sch_SourcePrimitiveComponent.add` 成功放置 R1（带真实立创编号）。

**阶段 7：演示视频录制**
- 搭建自动化录制工具链：`scripts/recorder.py`（mss 抓屏 + imageio-ffmpeg 编码，按真实耗时校正播放速度避免快进）、`scripts/record_demo.py`（一键启动 kiosk 全屏驾驶舱并录制）。
- `demo/cockpit.html` 自播放演示驾驶舱：6 场景时间轴（痛点→CLI接入→从零建工程→合规放行→违规拦截→确定性闭环），数据来自真实运行结果。
- 排障：录屏线程丢帧（改流式单线程）、Edge 弹窗污染（独立 user-data-dir + 禁同步/扩展）、播放快进（按真实耗时 setpts 校正）、焦点被 WorkBuddy 抢占（录制期间不调用工具）。
- 最终交付 `demo/demo.mp4`：110 秒 / 1280×720 / H.264，6 场景按正常时间轴完整覆盖，画面干净。

## 2026-12-08（深夜）— GitHub 开源交付

- 用 gh CLI（已登录账号 KERWINwzd，token 含 repo 权限）创建公开仓库 `KERWINwzd/lceda-nilm-agent`。
- git over HTTPS 在本机代理下反复失败（schannel TLS 中断 / 502 / HTTP2 framing），改用 GitHub Contents API 逐文件上传：25 个文件全部到位（含 867KB 演示视频）。
- 通过 API 验证：仓库公开、HTTP 200、README 内容正确、视频大小正确。
- 将 README 与 cockpit.html 中的占位链接替换为正式仓库地址。

## 2026-12-08（21:36）— 会话还原，保持进行中（不归档）

- 用户决定**不归档**：将 19:17 主会话的上下文还原为项目内活文件 `SESSION_RESTORE.md`（时间线 / 状态 / 环境 / 命令 / 踩坑 / 开放项 / 继续工作入口），后续会话加载即可接上。
- 状态确认：GitHub 仓库 `archived=false`、`private=false`、默认分支 `main`；本地 git 干净、分支已对齐 `main`；10/10 测试通过；本地与远端文件集合一致（两个 real_netlist.json 仅 CRLF 归一化差异，字节内容相同）。
- 21:28 会话补记：`.gitignore` 放行 `demo/cockpit.html`（提交 `b908562`），并同步 `.gitignore` 到远端 `main`；此前该文件被 `*.html` 规则排除、本地未跟踪。
- 结论：项目处于**活跃开发**状态，不做归档；演示视频、原理图、验收表、连续开发记录均已就绪，等待官方评分权重公布后再调整优先级。

## 后续计划
- [ ] 视官方公布的评分权重调整规则优先级与文档。
- [ ] 可选：真人出镜解说视频补录 / 云端工程导出到本地 / 按赛事通知补齐提交材料。
