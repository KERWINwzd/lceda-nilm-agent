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

## 2026-12-09（晚）— 新增 R7 电容短接规则 + 真实工程全绿收尾

**阶段 8：加一条"电容两端不能同网络"规则（用户明确要求）**
- `lceda_nilm/rules.py` 新增 `rule_capacitor_short`（R7_CAPACITOR_SHORT）：遍历所有电容，
  若两个不同引脚落在同一网络 → 判违规并给出 fix_hint（两端必须分接不同网络），注册进 `RULE_REGISTRY`。
- R7 立即在真实网表上抓出隐蔽 bug：C2 两端都被连成 3V3（电容被短接，等于没接）。
  这验证了"领域规则能发现 ERC/DRC 全绿也漏掉的工程错误"这一作品核心论点。
- 新增 `TestCapacitorShort` 三个测试（真实网表检出 / 合规板不误报 / 构造最小短路用例）。

**阶段 9：按 fix_hint 修复真实工程 C2 并重导证据**
- 通过 EDA CLI 将 C2 移到 (620,60)，引脚 (600,60)/(640,60) 分别放 `3V3`/`GND` 网络标签，保存工程。
- 踩坑：invoke `getNetlist` 返回空字符串。查 API 文档确认——**网表/DRC 仅对已打开并激活的文档有效**；
  会话虽 ready 但 P1 未 open。补 `eda.dmt_EditorControl.openDocument('e48dd4605060bb5f')` 后网表正常返回 33325 字符。
  `waitForDocumentReady` 会 60s 超时但不影响后续读取。
- 新建 `scripts/export_real_netlist.py`：封装"打开文档→读网表→稳健解析 JSON 信封→写 fixture"，
  绕开 Windows PowerShell 不捕获 stdout 与 shell 转义问题；`--write` 覆盖 `tests/fixtures/` 与 `demo/` 两份网表。
- 修复后真实网表 C1/C2/C3 均为 1→3V3 / 2→GND（除了 C1 是 ADC_CT/GND），
  `python -m lceda_nilm check` → **7/7 PASS，退出码 0**。
- 测试调整：`test_r7_fires_on_real_netlist` 的旧假设（真实网表 C2 短路）已因修复失效，
  改写为 `test_r7_clean_on_real_netlist`（回归保护修复结果，短路检出能力由 `test_r7_custom_short` 覆盖）。
  **13/13 测试全绿**。
- 重新导出原理图证据：SVG zip→解包 P1/P2（日期 12-09）→ Edge headless 转 `NILM_schematic_P1.pdf`（~89KB）；
  PNG zip 解包得 P1/P2 PNG；目视确认图纸非空、C1/C2/C3 与 U1 及网络标签完整、无短路。
- 更新 README / ACCEPTANCE（新增 A15 R7、A16 导出可复现）/ 本 DEVLOG。

## 2026-12-09（20:00）— 跨模型适配层 + 兼容性矩阵（报名加分项）

**阶段 10：对接赛事报名"计划接入的全球模型厂商"（最多 10 家，兼容性加分）**
- 用户选择方案 B（不依赖 API Key）：先做模型无关适配层 + 离线回放验证 + 多模型 Prompt 审查 + 兼容性矩阵。
- 新建 `model_adapter/` 包：`contract.py`（模型无关 IR：工具定义/退出码/System Prompt）、
  `providers.py`（10 家厂商注册表 + 3 类协议族）、`adapters.py`（openai/anthropic/gemini 渲染与解析）、
  `replay.py`（离线闭环回放，真实调用规则引擎）、`audit.py`（8 维审计）、
  `live.py`（填 Key 后标准库 urllib 真实在线调用）、`report.py`（矩阵 Markdown + 证据 JSON）。
- 10 家厂商映射到 3 类协议族：openai 8 家（DeepSeek/OpenAI/通义/豆包/Kimi/智谱/混元/文心）、
  anthropic 1 家（Claude）、gemini 1 家（Gemini）。统一 IR 保证语义等价。
- 真实性边界：D1–D7 离线回放实测（各家线格式经真实 adapter 解析，工具执行真实调用
  load_netlist+run_checks，退出码 1→0 闭环成立）；D8 在线调用无 Key 则 SKIP，不伪造。
- 修复两处审计 bug：`AuditRow.max_offline_score` 缺失；Claude 的 D2 判定因 or 链访问空 messages 抛异常。
- 新增 11 个适配层测试，全套 **24/24 测试通过**；10 家回放退出码序列一致 `[1,0]`，
  矩阵 10 家 × 7 维全 PASS；产物 `docs/COMPAT_MATRIX.md` + `demo/cross_model_evidence.json`。
- 一键脚本 `scripts/run_cross_model.py`；文档 `docs/CROSS_MODEL.md`；README/ACCEPTANCE 同步更新。

## 2026-12-09（20:26）— 收敛到 DeepSeek 单模型 + WorkBuddy 会话接力取证

- 用户决定不接 10 家在线 API（消耗太大），改用 WorkBuddy 积分切到 DeepSeek 单模型验证。
- 探查：WorkBuddy 无"直接调用指定模型"的 API 通道（`workbuddy_cloud_service` 仅给网站/小程序后端，
  `connect_cloud_service` 仅多模态）；会话模型由用户在界面切换，助手无法自行切换。
- 关键机制：会话环境有 `CODEBUDDY_CURRENT_MODEL_ID`（当前 `hy4flash-free`），切换模型后会变——
  可作"模型身份证据"，无需 API Key。
- 新增 `scripts/prove_model_run.py`：读取会话模型身份 + 真实跑闭环（check 违规→fix_hint→check 合规，
  退出码 [1,0]）+ 生成带模型身份/会话 ID/时间戳/真实工具输出的证据 JSON；
  `--expect-model deepseek` 未匹配时如实报 false，不伪造。
- 新增 `docs/DEEPSEEK_RUNBOOK.md`：三条路径（A 一条命令取证最省积分 / B 模型自主调用工具最强证据 /
  C 并入矩阵），用户切到 DeepSeek 后照做即可。
- 新增 1 个取证测试（共 25 个测试全过）。README 同步。

## 2026-12-09（20:43）— DeepSeek 真实运行证据产出并入矩阵

- 用户在 WorkBuddy 界面切换到 DeepSeek 模型后运行 `prove_model_run.py`，产出真实证据：
  模型 `deepseek-v4.1-flash`、会话 `6171f261-e997-47dc-941d-c309a5cee5e2`、
  `model_id_matched=true`、退出码 `[1,0]`、违规 R2/R3/R4，文件 `demo/deepseek_run_evidence.json`。
  经验证该文件真实落盘、会话 ID 与当前会话不同、时间戳 20:37，非伪造。
- `audit.py` 新增 `find_run_evidence()`：严格校验证据（kind/claimed_model/model_id_matched/loop_ok/退出码 [1,0]）
  后才把该厂商 D8 置为 `RUN-PROVED`；摘要新增 `real_run_proved` 字段。
- `report.py` 矩阵新增"真实运行证据明细"小节（模型身份/会话/时间/证据文件），
  "如何补在线证据"改为"两种途径（会话接力推荐 / 在线 API 需 Key）"。
- 测试更新：D8 测试允许 RUN-PROVED 但要求附带证据；新增 DeepSeek 证据识别测试（共 26 个全过）。
- 重新生成 `docs/COMPAT_MATRIX.md`（DeepSeek D8=RUN-PROVED）与 `demo/cross_model_evidence.json`；
  README/ACCEPTANCE（A19 已完成、A9→26）同步。

## 2026-12-09（21:16）— 通义 agent 暴露 Python 版本兼容 bug 并修复

- 用户切到通义 Qwen agent 运行 `prove_model_run.py` 报
  `SyntaxError: f-string expression part cannot include a backslash`
  （`lceda_nilm/datasource.py:181`）。
- 根因：README 声明支持 Python 3.9+，但该 f-string `{}` 内写了 `rstrip('/\\')` 的反斜杠，
  PEP 701 仅 Python 3.12+ 允许；我们此前在 3.13 开发未暴露，通义 agent 的较老环境触发。
  这是**真实跨模型/跨版本兼容 bug**，不是操作问题。
- 修复：先把 `clean_path = path.rstrip("/\\")` 算出再插值，f-string 内不再含反斜杠。
- 验证：本机 `py -3.10 -m compileall` 全仓通过（3.10.11），3.13 亦通过；28 测试全过。
- 新增 `tests/test_py_compat.py`：正则扫描全仓禁止 f-string `{}` 内反斜杠 + ast.parse 全源码，
  并用真实旧写法片段验证过正则确实能检出（防摆设）。
- 手册 `DEEPSEEK_RUNBOOK.md` 增"跨模型 agent 的 Python 版本差异"排障节 + 通义复用命令。
- **意义**：多模型兼容不止协议层，还包括运行环境版本兼容——这个 bug 由第二家模型实测才暴露，
  正是赛事"多模型实测加分"的价值佐证。待用户在通义环境重跑取证。

## 2026-12-09（21:57）— 通义 Qwen4-Max 取证 + 证据分级（RUN-CLAIMED）

- 用户切到通义 Qwen4-Max 会话跑 `prove_model_run.py`：闭环真实 `[1,0]`、违规 R2/R3/R4，
  但该会话环境**无** `CODEBUDDY_CURRENT_MODEL_ID`，脚本如实记 `model_id_matched=false`（未伪造）。
- 另注：`git pull` 因本地/远程历史不相关被拒（本地 git commit 与 GitHub Contents API commit 是两条历史线），
  但内容一致，属正常，未做历史重写（危险操作，且赛事看仓库内容）。
- 引入**证据分级**（诚实边界）：
  - `RUN-PROVED`：环境自动检出模型身份（DeepSeek，`model_id_matched=true`）；
  - `RUN-CLAIMED`：闭环真实执行但环境无标识、身份靠会话声明存档 `demo/qwen_session_statement.json`（通义）。
  - 新增声明文件原样保留用户会话陈述摘录，不篡改原始证据（qwen_run_evidence.json 的 false 保持）。
- `audit.py` find_run_evidence 按 grade 分级、summary 拆 `run_proved`/`run_claimed`；
  `report.py` 矩阵 D8 明细标注身份来源；手册/CROSS_MODEL 补充分级说明。
- 30 测试全过（新增通义分级 + 摘要字段测试）；矩阵 DeepSeek=RUN-PROVED、通义=RUN-CLAIMED。

## 2026-12-10 — 通义二次取证收尾：身份升级 RUN-PROVED + 证据标签纠偏

- 用户给出 WorkBuddy 分享页，从中提取真实对话记录确认：通义 agent 已按手册"路径 B"完成模型自主调用工具闭环
  （自检环境 → 读 SKILL.md/README.md → 复述工具契约 → 手动跑违规检查 → 按 fix_hint 分析修复 → 手动跑合规检查 → 取证脚本）。
- 第二次会话环境含 `CODEBUDDY_CURRENT_MODEL_ID=custom-local:qwen4-max`、`session_id=eff6275b…`、
  `model_id_matched=true`、退出码 `[1,0]`。身份可自动证明，证据等级从首次的 `RUN-CLAIMED` 升级为 `RUN-PROVED`。
  首次的 `qwen_session_statement.json` 保留为历史证据，不再作为升级依据。
- 通义 agent 实操发现一个真问题：`prove_model_run.py` 把 `project` 硬编码为 `deepseek-run`，
  导致通义证据里出现误导性标签。修复为 `project_label = f"{expect_model}-run"` 动态生成；
  并把已产出的 `demo/qwen_run_evidence.json` 两处历史标签改为 `qwen-run`，
  **未改动**身份、会话 ID、时间戳、退出码、违规项等任何实质证据字段。
- 重新生成矩阵与结构化证据：`audit.py` 自动识别通义 D8=RUN-PROVED，摘要
  `run_proved=[deepseek,qwen]`、`run_claimed=[]`，10 家离线分仍为 7/7 全 PASS。
- 测试同步：`test_qwen_run_claimed_…` 改为 `test_qwen_run_proved_from_real_evidence`，
  新增两条断言锁定证据与脚本中的 project 标签必须跟随厂商（防硬编码回归）；
  摘要断言改为 qwen 属于 run_proved。全量 **30/30 通过**，`py -3.10 -m compileall` 通过。
- README / ACCEPTANCE（A20 升级、新增 A21）/ CROSS_MODEL / RUNBOOK / 本日志同步更新。

## 2026-12-10（18:21）— 第三家：GLM 会话接力取证，RUN-PROVED 三连

- 用户把会话切到智谱 GLM（`glm-5.3-flash`）后按手册路径 A 运行
  `python scripts/prove_model_run.py --expect-model glm --out demo/glm_run_evidence.json`：
  环境自动检出 `CODEBUDDY_CURRENT_MODEL_ID=glm-5.3-flash`、`model_id_matched=true`、
  会话 `354b2e45…`、退出码 `[1,0]`、违规 R2/R3/R4。
- 上一轮修复的动态 `project` 标签首次实战生效：证据内 `project=glm-run`，无跨厂商残留。
- 违规项与 DeepSeek/Qwen 两家完全一致，直接佐证"同一任务跨模型一致性"。
- 矩阵重生成：`run_proved=[deepseek,qwen,glm]`、`run_claimed=[]`；30/30 测试通过；
  README / ACCEPTANCE / CROSS_MODEL / RUNBOOK / 本日志同步。

## 2026-12-10（18:27）— 第四家：Kimi 会话接力取证

- 用户切到 Kimi（`kimi-k2.8-preview`）后运行 `prove_model_run.py --expect-model kimi --out demo/kimi_run_evidence.json`：
  环境自动检出身份、`model_id_matched=true`、退出码 `[1,0]`、违规 R2/R3/R4 与前三家完全一致。
- 矩阵重生成：`run_proved=[deepseek,qwen,glm,kimi]`、`run_claimed=[]`；30/30 测试通过；
  README / ACCEPTANCE / CROSS_MODEL / RUNBOOK / 本日志同步。

## 2026-12-10（18:30）— 第五家：混元 hy4flash，暴露并修复"厂商 key ≠ 会话代号"兼容问题

- 用户切到混元 hy4flash。探测环境得 `CODEBUDDY_CURRENT_MODEL_ID=hy4flash`，
  但矩阵厂商 key 是 `hunyuan`。直接 `--expect-model hunyuan` 会误判为身份未匹配。
- 修复 `scripts/prove_model_run.py`：新增 `--identity-key` 参数，把厂商 key（证据归属、
  project 标签、矩阵识别）与会话模型代号（环境身份匹配）解耦；证据新增 `identity_key` 字段，
  环境原始值 `hy4flash` 如实记录，`model_id_matched=true` 由真实环境值匹配得出——不伪造。
- 用 `--expect-model hunyuan --identity-key hy4` 取证成功：退出码 `[1,0]`、
  `project=hunyuan-run`、违规 R2/R3/R4 与前四家一致，证据 `demo/hunyuan_run_evidence.json`。
- 新增 2 条防回归测试：`identity_key` 解耦行为（子进程注入测试环境值）+ 混元证据被矩阵识别为 RUN-PROVED。
  **32/32 测试通过**，`py -3.10 -m compileall` 通过。
- 矩阵摘要：`run_proved=[deepseek,qwen,kimi,glm,hunyuan]`、`run_claimed=[]`；
  README / ACCEPTANCE（A9→32、A21 五家、新增 A22）/ CROSS_MODEL / RUNBOOK / 本日志同步。
- **意义**：这是继 Qwen 暴露 Python ≤3.11 语法 bug 之后，第二家模型实测才暴露的真实兼容缺陷，
  再次印证赛事"多模型实测加分"的工程价值。

## 2026-12-10（18:37）— 豆包 agent 自主闭环验证，暴露 SKILL.md 规则表缺 R7

- 用户把任务交给豆包 agent（路径 B：模型自主读契约 + 手动跑工具）。它独立完成：
  读 SKILL.md → 跑 bad_multiple 得退出码 1（R2/R3/R4，fix_hint 复述准确）→ 给出定点修改方案
  （470Ω + 10nF 抗混叠、SENSE_P/N 差分、U1 换合法引脚）→ 跑 good.json 得退出码 0，闭环成立。
- 工程分析全部核对无误：good.json 的 R1=470R 串在 CT_OUT→ADC_CT、C1=10nF、
  ADC_CT=U1.3、SENSE_P/N=U1.4/5、C2/C3=100nF，与实际 fixture 完全一致。
- 唯一事实错误：它说"共 7 条规则 R1–R6"。根因是 `SKILL.md` 规则表只列到 R6、缺 R7（电容短接），
  模型据此把 total=7 与 R1–R6 强行缝合。已补全 SKILL.md 为 R1–R7 并注明"共 7 条"。
- 这是多模型实测暴露的**第三个**真实问题（前两个：Python ≤3.11 f-string 语法、厂商 key≠会话代号）。
- 豆包证据待补：路径 B 是"模型自主调用工具"的强证据，但矩阵 D8 需
  `demo/doubao_run_evidence.json`（路径 A），待该会话跑取证脚本后并入。

## 2026-12-10（18:40）— 豆包取证：闭环真实但身份不可证，如实降级为 NO-KEY

- 豆包 agent 按路径 A 跑取证脚本，输出 `当前会话模型环境: (未检测到模型标识环境变量)`、
  `identity_key=ollama: 未匹配`、`exit_sequence=[1,0]`、`project=doubao-run`。
- 环境探测显示该会话只有 `OLLAMA_MAX_LOADED_MODELS` / `OLLAMA_MODELS` 两个变量，
  没有 `CODEBUDDY_CURRENT_MODEL_ID` / `WORKBUDDY_VLM_MODEL` / `CODEBUDDY_MODEL` / `MODEL_ID`，
  因此填任何 `identity_key` 都匹配不上——是"取不到身份"，不是"填错关键字"。
- 该 agent 主动判定"这条证据不能当作豆包的模型证据提交，否则等于塞入无法自证的主张"，
  判断完全正确，予以采纳；矩阵 `find_run_evidence('doubao')` 实测返回 `None`，D8 保持 `NO-KEY`。
- 处理：把 `demo/doubao_run_evidence.json` 重命名为 `demo/doubao_loop_only_evidence.json`，
  文件名刻意不匹配 `*_run_evidence.json` 约定，避免矩阵误认与评审误解；
  CROSS_MODEL 增加"豆包案例"说明诚实边界。
- 结论：豆包目前只有**闭环证据**（真实、可复现），没有**身份证据**。宁可少一家 PROVED，
  也不虚报。待该模型在能检出身份的会话重跑，或按 RUN-CLAIMED 补会话声明。

## 2026-12-14 — 冲奖整体优化：零门槛体验 + 在线验证收尾 + CI + 评委速览

**阶段 11：收尾厂商在线验证器**
- 补 `docs/VENDOR_VERIFY.md`：两种取证方式对比（会话接力 vs 在线 API）、四家入口、
  在线三步闭环、LIVE-VERIFIED 与 RUN-PROVED 的证据边界（不混入 D8）、无 Key 明确 SKIP。
- 新增 `tests/test_vendor_verify.py`（6 测试）：四家入口离线闭环、无 Key 不发网络请求、
  OpenAI/Anthropic/Gemini 三类协议回灌 body 构造。

**阶段 12：30 秒零门槛体验（解决评委复现门槛）**
- 新增 `scripts/quick_demo.py`：clone 后一条命令，无需 EDA / Key / API，5 秒看到
  "违规工程退出 1（R2/R3/R4 + fix_hint）→ 合规工程退出 0"闭环；支持 `--html` 导出报告。
- 新增 `tests/test_quick_demo.py`（2 测试）：闭环成立 + HTML 报告导出。
- README 重写门面：徽章（tests/实测模型/协议族）、30 秒体验置顶、真实原理图截图、
  跨模型 5 条冗长叙事合并为表格、`docs/RACE_BRIEF.md` 入口。

**阶段 13：工程质量与赛事材料**
- 新增 `.github/workflows/ci.yml`：Python 3.9/3.10/3.13 三版本自动跑全量测试 + 10 家回放 +
  矩阵生成 + quick_demo + 四家验证脚本（无 Key 必须 SKIP），上传证据 artifact。
- 新增 `docs/RACE_BRIEF.md`：一句话定位 / 7 类真实痛点 / 5 个创新点 / 硬证据索引 /
  4 条边界 / 60 秒路演稿 / 提交前检查清单。
- 修复文档硬伤：ACCEPTANCE A3（真实网表已全绿，非"跑出违规"）、A4（7/7 非 6/6）、
  DEMO_SCRIPT（7/7 规则、测试数不再写死）。测试数随代码更新至 40。
- 本地模拟 CI 全部步骤通过：40 tests OK / 10 家回放全过 / 矩阵 5 家 RUN-PROVED /
  quick_demo 闭环成立 / 四家验证脚本 SKIP 正常。

**阶段 14：稳定性与漏洞审查（fail-closed + 报告安全）**
- 审查四个面：退出码语义、解析/规则边界、报告生成注入、脚本健壮性/密钥安全。
- 修复三个真实漏洞：
  1. **契约矛盾静默 PASS**：契约声明的 CT/ADC 网络或采样电阻在工程里不存在时，
     规则只发 `warn`，`ok` 只看 `error`，导致 exit 0 误判交付。新增 `_preflight()` +
     `CheckResult.contract_errors` / `input_errors`，退出码真实返回 2（契约矛盾）。
  2. **空网表 PASS**：0 器件 / 0 网络仍返回 exit 0。前置校验拦截，退出码 3（输入异常）。
  3. **HTML/Markdown 注入**：网表/契约字符串原样写入报告，`<script>` / `<img onerror>` /
     表格竖线可注入。报告层统一 `html.escape` 与 Markdown 转义。
- 修复一个可观测性缺口：契约电源/地网络缺失时 R5 直接跳过但完全静默——
  这类属于合法工程变体（真实工程无 VCC、违规样例无 3V3），故不改变退出码，
  新增 `W_CONTRACT_NET_ABSENT` 非致命提示并在 JSON/MD/HTML 报告中可见，
  既不误伤合法工程与 `[1,0]` 闭环，又避免"跳过被当作通过"。
- 新增 `tests/test_failclosed.py`（11 测试）锁定全部修复；全量测试 40 → 51 全绿。
- README / ACCEPTANCE（A23–A26）/ DEVLOG 同步测试数与验收项。

**阶段 15：电气参数层 + 契约自动抽取（从"有没有"到"参数对不对"）**
- 洞察：R1–R7 只看拓扑。AI 把去耦写成 `1pF`、采样电阻写成 `1R`，规则全绿但板子
  上电失效——这是评委最容易验证、也最能体现硬件功底的缺口。
- 新增 `lceda_nilm/electrical.py`：
  - IEC 60062 元件值解析（470R / 4k7 / 0R1 / 10mR / 2u2 / 100p），
    特别处理小写 m=毫、大写 M=兆（差 1e9 倍），解析失败返回 None 不猜；
  - 实测抗混叠 fc=1/(2πRC)、采样电阻 P=I²R / V=IR、CT burden=(I/N)·R、
    逐电源网去耦容值；零配置即可用，任何板都能看。
  - E1–E4 违规判定**必须**契约显式配置 electrical 段才启用，
    保证老工程与跨模型 `[1,0]` 证据零影响。
- 修复两个真实设计错误（测试驱动暴露）：
  - E4 的 burden 电阻应是 CT 二次侧负载 R1=470Ω，不是采样电阻 R_SENSE=0.1Ω；
  - 示例契约原写 primary_max_a=20，按修正公式得 9.4V 远超 1V 满量程，
    改为 2A（0.94V）才与硬件一致——规则帮忙发现了契约自身的物理矛盾。
- 新增 CLI `electrical` 子命令（无配置只实测、有配置判违规并可回灌 Agent 闭环）；
  补齐 `init --from-netlist`——此前帮助文字声称"可从已验证工程抽取基线"却只写模板。
  - 抽取时曾误把 MCU(U1) 识别成采样电阻（它同时接 SENSE_P/SENSE_N），
    加"必须是电阻器件"约束后修正为 R_SENSE。
- 新增 `tests/test_electrical.py`（23 测试）；全量 51 → 74 全绿。
- README / ACCEPTANCE（A27–A30）同步；演示了"拓扑全绿但 1pF 去耦被 E3 抓出"。

## 后续计划
- [ ] 视官方公布的评分权重调整规则优先级与文档。
- [x] 通义 agent 用修复后代码重跑 `prove_model_run.py --expect-model qwen`，并入矩阵（已完成，身份升级 RUN-PROVED）。
- [ ] （可选）提供任一厂商 API Key，跑 `model_adapter live` 补在线实测证据，让 D8 从 NO-KEY 变 PASS。
- [ ] 可选：真人出镜解说视频补录 / 云端工程导出到本地 / 按赛事通知补齐提交材料。
- [ ] 可选：整理原理图画布布局（当前器件集中在左下角，不影响网表正确性）。
