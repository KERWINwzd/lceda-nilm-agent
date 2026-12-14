# lceda-nilm-agent

> 参赛话题：#嘉立创EDA AI生态热身赛

> 嘉立创EDA AI 驱动硬件开发工具生态热身赛 · AI Agent 赛道参赛作品
> NILM 电流采集板「许愿式设计 + 领域契约自检」闭环 Skill

![Python](https://img.shields.io/badge/Python-3.9%2B-blue)
![License](https://img.shields.io/badge/license-MIT-green)
![Tests](https://img.shields.io/badge/tests-74%20passed-brightgreen)
![Verified models](https://img.shields.io/badge/verified%20models-5%20RUN--PROVED-orange)
![Protocol families](https://img.shields.io/badge/protocol%20families-3-purple)

> ℹ️ CI 配置见 `.github/workflows/ci.yml`（副本 `docs/CI_WORKFLOW.yml`）：3 个 Python 版本自动跑全量测试 + 矩阵 + 演示。启用需仓库 token 具备 `workflow` scope；本地已按该配置全步骤模拟通过。

**一句话**：AI 用嘉立创 EDA CLI 画完电流互感器采集板后，本工具在交付前做一道确定性门禁，拦住 ERC/DRC 全绿但上电翻车的领域陷阱（互感器隔离、抗混叠 RC、开尔文采样、幻觉引脚、去耦、DNP 暗桥、电容短接）。

## 30 秒看懂（零门槛，无需 EDA / Key）

```bash
git clone https://github.com/KERWINwzd/lceda-nilm-agent.git && cd lceda-nilm-agent
python scripts/quick_demo.py
```

真实输出（同一套规则引擎，两个工程，不是预设答案）：

```
[违规工程（AI 常犯的 3 个错）]
  退出码 1 (VIOLATION)  规则 4/7  违规 3
  ✗ R2_ANTIALIASING_RC: ADC 采样网络 ADC_CT 缺少抗混叠 RC
    fix_hint → 串联 100Ω~1kΩ 电阻 + 就近 1nF~100nF C0G 对地
  ✗ R3_SENSE_KELVIN: 采样电阻未做独立开尔文采样
  ✗ R4_PIN_LEGALITY: 引脚 U1.22 不存在

[按 fix_hint 修正后的工程]
  退出码 0 (PASS)  规则 7/7  违规 0  ✓ 可交付

闭环：1 → 0  成立
```

![NILM 电流采集板原理图](demo/NILM_schematic_P1.png)

> 📄 **评委速览**：`docs/RACE_BRIEF.md`（痛点 / 创新 / 证据索引 / 边界 / 60 秒路演稿）

## 赛题契合

| 赛事硬要求 | 本作品如何满足 |
| --- | --- |
| 实质接入 CLI 或 .eprj3 数据 | `lceda_nilm/cli.py` 真实调用 `lceda-pro` 的 `doctor` / `invoke` / `getNetlist('JLCEDA')`；`datasource.py` 解析 `.eprj3` 离线工程 |
| AI Agent 赛道须接入模型 | SKILL.md 定义 Agent 闭环：模型改图 → 本工具 check → 按退出码自修复；`model_adapter/` 覆盖 10 家全球模型厂商 |
| 多模型兼容性加分 | 3 类协议族覆盖报名 10 家厂商；**已实测 5 家**（DeepSeek/Qwen/GLM/Kimi/混元，均 RUN-PROVED），其余仅作协议兼容覆盖、不宣称实测。`docs/COMPAT_MATRIX.md` + `demo/*_run_evidence.json`，详见 `docs/CROSS_MODEL.md` |
| 原创开发 | 赛事期间新建仓库，见 Git 连续提交记录 |
| 中文 README + 目标验收表 | 本文件 + `docs/ACCEPTANCE.md` |
| ≥3 个可运行测试案例 | `tests/` 下 74 个 unittest + 多类工程 fixture，全部可跑（含 fail-closed / 注入防护回归） |
| 演示视频 | `demo/demo.mp4`（110 秒，6 场景完整演示）+ `docs/DEMO_SCRIPT.md` |
| 连续开发记录 | `docs/DEVLOG.md` + Git commit |

## 快速开始

环境：Node.js 18+、Python 3.9+、嘉立创 EDA 专业版（含 `lceda-pro` CLI）。零第三方 Python 依赖。

```bash
git clone https://github.com/KERWINwzd/lceda-nilm-agent.git && cd lceda-nilm-agent

# 1) 确认 CLI 端点（需先启动嘉立创 EDA 专业版）
python -m lceda_nilm doctor

# 2) 生成硬件契约模板，按你的工程编辑
python -m lceda_nilm init --out hardware-contract.json

# 3) 从真实 EDA 工程读取网表（在已打开原理图的会话）
python -m lceda_nilm netlist --out netlist.json

# 4) 执行领域门禁检查（退出码 0=通过 1=违规）
python -m lceda_nilm check netlist.json --contract hardware-contract.json --format md

# 5) 跑全部测试
python -m unittest discover -s tests -v
```

无需 EDA 账号也能用离线模式：`python -m lceda_nilm check <.eprj3目录>`。

## 架构

```
AI Agent（任意模型 / Claude Code / Cursor / WorkBuddy）
   │ 自然语言改图
   ▼
lceda-pro CLI ──invoke──▶ eda.sch_Netlist.getNetlist('JLCEDA')  ─┐
                                                                ├─▶ Netlist IR
.eprj3 离线目录 ──parse_eprj3──▶ COMPONENT / NET / WIRE 行 ─────┘
                                                                │
                                        ┌───────────────────────┘
                                        ▼
                    rules.py 领域规则引擎（R1–R7 拓扑，确定性）
                                        ▼
                    electrical.py 电气实测（fc/功耗/burden/容值）
                                        ▼
                    CheckResult ──▶ JSON / Markdown / HTML 报告 + 退出码
                                        ▼
                        Agent 按 fix_hint 自修复，直到退出码 0
```

## 跨模型兼容

工具内核模型无关；`model_adapter/` 把统一工具契约渲染成 3 类线格式，覆盖报名填写的 10 家厂商：

| 协议族 | 覆盖厂商 |
| --- | --- |
| `openai` function calling | DeepSeek、OpenAI GPT、通义千问、豆包、Kimi、智谱 GLM、腾讯混元、百度文心 |
| `anthropic` tool_use | Claude |
| `gemini` functionDeclarations | Google Gemini |

- **同一任务**：所有厂商共用一份 System Prompt、工具定义与退出码语义；
- **实测证据**：10 家 × 8 维矩阵见 `docs/COMPAT_MATRIX.md`，结构化记录见 `demo/cross_model_evidence.json`；
- **真实性**：协议/工具/闭环为离线回放实测；五家模型均由**会话环境自动检出身份**，闭环真实 `[1,0]`，矩阵标 `RUN-PROVED`；无 Key 的厂商标 `NO-KEY`、不伪造。首次 Qwen 的会话声明证据作为历史保留（`RUN-CLAIMED` 机制仍在）。

| 已实测模型（均 RUN-PROVED） | 会话身份标识 | 证据文件 |
| --- | --- | --- |
| DeepSeek | `deepseek-v4.1-flash` | `demo/deepseek_run_evidence.json` |
| 通义 Qwen4-Max | `custom-local:qwen4-max` | `demo/qwen_run_evidence.json` |
| 智谱 GLM | `glm-5.3-flash` | `demo/glm_run_evidence.json` |
| Moonshot Kimi | `kimi-k2.8-preview` | `demo/kimi_run_evidence.json` |
| 腾讯混元 | `hy4flash`（厂商 key=hunyuan，用 `--identity-key hy4` 解耦） | `demo/hunyuan_run_evidence.json` |

五家违规项完全一致（R2/R3/R4），直接佐证"同一任务跨模型一致性"。通义会话还自主完成了"读契约→手动跑违规/合规检查→按 fix_hint 分析"的工具闭环。

- **一键复现**：`python scripts/run_cross_model.py`；会话取证手册 `docs/DEEPSEEK_RUNBOOK.md`；详细说明 `docs/CROSS_MODEL.md`。
- **在线 API 验证脚本**（有 Key 时用）：`scripts/verify_openai.py` / `verify_anthropic.py` / `verify_doubao.py` / `verify_gemini.py`，真实 HTTP 调用 → 解析工具调用 → 真实执行 → 回灌；无 Key 明确 `SKIP`，详见 `docs/VENDOR_VERIFY.md`。

## 内置规则

| 规则 | 真实工程陷阱 | 修复建议 |
| --- | --- | --- |
| R1 CT 隔离保护 | 二次侧无 TVS/限流，浪涌打穿 ADC | 串限流电阻 + TVS/隔离运放 |
| R2 抗混叠 RC | ADC 输入无低通，谐波特征被噪声污染 | 串 100Ω~1kΩ + 对地 1nF~100nF C0G |
| R3 开尔文采样 | 采样电阻未独立走线，功率地压降串入 | SENSE_P/SENSE_N 独立网络 |
| R4 引脚合法性 | AI 幻觉出不存在的引脚号 | 按数据手册核对，固件同步 |
| R5 电源去耦 | 电源脚旁无 100nF | 就近放对地电容 |
| R6 DNP 暗桥 | 调试 0Ω 未删，意外短接总线 | 删除或标 DNP 并从网络移除 |
| R7 电容短接 | 电容两端接到同一网络，等于没接 | 两端必须分接不同网络（如 3V3 与 GND） |

**电气参数层（E1–E4，可选）**：上面 7 条只回答"有没有这个元件"，不回答"参数对不对"。AI 把去耦写成 `1pF`、采样电阻写成 `1R`，R2/R5 依然 PASS，但板上电就失效。`electrical.py` 解析真实 IEC 元件值（`470R`/`4k7`/`10nF`/`0.1R`），算出工程师真正关心的量：

| 规则 | 实测计算 | 抓什么错 |
| --- | --- | --- |
| E1 抗混叠 fc | `fc=1/(2πRC)` | fc 低于信号带宽 / 高于 Nyquist，滤波无效或混叠 |
| E2 采样电阻 | `P=I²R`、`V=IR` | 电阻烧毁 / ADC 削顶 |
| E3 去耦容值 | 逐电源网解析容值 | `1pF` 占位电容被当作去耦 |
| E4 CT burden | `V=(I/N)·R_burden` | 一次侧大电流时 ADC 超量程 |

```bash
# 零配置：只实测不判定，任何板都能看
python -m lceda_nilm electrical tests/fixtures/good.json
# 带电气规格契约：启用 E1–E4 违规判定（退出码 1 + fix_hint，Agent 可继续闭环）
python -m lceda_nilm electrical tests/fixtures/good.json --contract examples/electrical-contract.json
# 从已验证好板抽取契约基线（补齐手写网络名/位号的痛点）
python -m lceda_nilm init --from-netlist tests/fixtures/good.json --out my-contract.json
```

契约加 `"electrical"` 段才启用判定；不加则只输出实测值，**既有工程与跨模型 `[1,0]` 证据零影响**。规格样例见 `examples/electrical-contract.json`，需按实际设计填写（电流/带宽/满量程）。

## 退出码（Agent/CI 可直接消费）

| 码 | 含义 | Agent 动作 |
| --- | --- | --- |
| 0 | 全部通过 | 汇报完成 |
| 1 | 违反硬件契约 | 按 fix_hint 修正后重跑 |
| 2 | 契约与工程矛盾 | 停下人工确认 |
| 3 | 文件/环境异常 | 检查路径与 CLI |

## 测试

```bash
python -m unittest discover -s tests -v
```

- `tests/fixtures/good.json` — 合规工程，期望退出 0
- `tests/fixtures/bad_isolation.json` — 互感器无保护，期望 R1 拦截
- `tests/fixtures/bad_multiple.json` — 抗混叠缺失 + 幻觉引脚 + 开尔文违规，期望 3 条违规
- 电容短接（R7）：`test_r7_custom_short` 构造两端同网的电容必须拦截；真实工程 C2 曾因两端都接 3V3 被 R7 抓出，修复为 1→3V3 / 2→GND 后由 `test_r7_clean_on_real_netlist` 锁定不误报
- 真实工程全绿：`TestRealProjectGreen` 对 `tests/fixtures/real_netlist.json` 跑 R1–R7 全部通过、退出码 0
- 确定性测试：20 次连跑报告 SHA-256 完全一致（当前共 74 个测试）
- Fail-closed 回归（`tests/test_failclosed.py`）：空网表 → 退出 3、契约对象不存在 → 退出 2、报告注入字符被转义；契约电源/地网络缺失只提示不误判（保留真实工程变体与 `[1,0]` 闭环）

## 演示视频

`demo/demo.mp4` 是 110 秒的自动化演示，覆盖 6 个场景：痛点 → CLI 接入 → 从零建工程 → 合规放行 → 违规拦截 → 确定性闭环。画面由 `demo/cockpit.html` 自播放驾驶舱生成，内容基于真实 CLI 运行结果。分镜脚本见 `docs/DEMO_SCRIPT.md`。

复现录制：
```bash
cd scripts && python record_demo.py
```
（`scripts/recorder.py` 用 mss 抓屏 + imageio-ffmpeg 编码，按真实耗时校正播放速度，避免计时器快进。）

## 目录结构

```
lceda-nilm-agent/
├── SKILL.md                  # Agent Skill 声明
├── README.md
├── demo/
│   ├── demo.mp4              # 演示视频（110 秒）
│   ├── cockpit.html          # 自播放演示驾驶舱
│   ├── NILM_schematic_P1.pdf # 原理图 PDF（可直接转发）
│   ├── NILM_schematic_P1.png # 原理图 PNG
│   ├── real_netlist.json     # 真实 CLI 网表存档
│   └── cross_model_evidence.json # 跨模型验证记录
├── scripts/
│   ├── quick_demo.py         # ★ 30 秒零门槛体验（无需 EDA/Key）
│   ├── recorder.py           # 屏幕录制器
│   ├── record_demo.py        # 一键录制
│   ├── export_real_netlist.py# 从真实 EDA 会话导出网表
│   ├── run_cross_model.py    # 一键跑跨模型兼容验证
│   ├── prove_model_run.py    # WorkBuddy 会话接力取证
│   ├── verify_vendor.py      # 厂商在线 API 通用验证器
│   └── verify_*.py           # 四家厂商验证薄入口（OpenAI/Claude/豆包/Gemini）
├── lceda_nilm/
│   ├── model.py              # Netlist IR 数据模型
│   ├── rules.py              # 领域规则引擎 R1–R7（核心）
│   ├── electrical.py         # ★ 电气实测 + E1–E4（元件值→fc/功耗/burden）
│   ├── contract_extract.py   # 从已验证网表抽取契约基线
│   ├── datasource.py         # JLCEDA/nets/.eprj3 三种数据源适配
│   ├── cli.py                # lceda-pro CLI 真实接入层
│   ├── report.py             # JSON/MD/HTML 报告
│   └── __main__.py           # 命令行入口
├── model_adapter/            # 跨模型兼容适配层（10 家 / 3 协议族）
│   ├── contract.py           # 模型无关 IR：工具/退出码/System Prompt
│   ├── providers.py          # 10 家厂商注册表
│   ├── adapters.py           # 三类协议渲染与解析
│   ├── replay.py             # 离线闭环回放（真实执行规则引擎）
│   ├── audit.py              # 兼容性审计 → 矩阵
│   ├── live.py               # 填 Key 后真实在线调用（零依赖）
│   └── report.py             # 矩阵 Markdown + 证据 JSON
├── tests/                    # 74 个单元测试 + 多类 fixture
├── references/               # CLI 配方 + NILM 设计规范
└── docs/                     # 验收表 + 演示脚本 + 开发日志 + 跨模型/取证/在线验证方案
```

## 已知边界

- 云端建工程 API 需要 EDA 账号登录；未登录时用离线 `.eprj3` 解析路径，功能完整。
- 规则检查是确定性兜底，不替代 ERC/DRC，也不做仿真；温升/噪声/保护速度需样机实测。
- 契约中的网络名、引脚白名单需按实际工程填写，默认值为模板示例。

## 许可

MIT
