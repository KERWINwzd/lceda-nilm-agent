# 跨模型兼容方案

> 对应赛事报名表「计划接入的全球模型厂商」（最多 10 家）与评分说明：
> **通过同一任务实测的厂商越多，兼容性加分越多；以提交作品时的验证记录为准。**

## 一、为什么本作品天然跨模型

本作品（AI Agent 赛道）的架构是**模型无关的确定性门禁**：

```
任意大模型 Agent ──工具调用──▶ 本工具 ──退出码 0/1/2/3──▶ Agent 自修复
```

- 大模型负责理解需求、改原理图；工具负责交付前的硬件契约自检；
- 两者之间只通过**工具定义（JSON Schema）+ 退出码 + fix_hint** 通信，不含任何厂商专有逻辑；
- 因此"接入新模型"= 换一套工具调用的线格式，工具内核一行不用改。

适配层（`model_adapter/`）把这个"换线格式"的事做成可复现、可验证的代码。

## 二、10 家厂商 → 3 类协议族

| 协议族 | 线格式 | 覆盖厂商 |
| --- | --- | --- |
| `openai` | `tools=[{type:function,function:{name,description,parameters}}]` | DeepSeek、OpenAI GPT、通义千问、豆包、Kimi、智谱 GLM、腾讯混元、百度文心（8 家，均提供 OpenAI 兼容端点） |
| `anthropic` | `content[]` 中 `type=tool_use` blocks | Claude（1 家） |
| `gemini` | `tools=[{function_declarations:[...]}]` | Google Gemini（1 家） |

只需实现 3 类适配器，即覆盖报名填写的 10 家全球厂商。厂商注册表见 `model_adapter/providers.py`，含每家的 Key 环境变量名、端点、默认模型。

## 三、同一任务（跨模型一致性基准）

所有厂商看到的是**完全相同**的：

1. **System Prompt**（`contract.build_system_prompt`）：强制流程 + 退出码 0/1/2/3 语义 + 边界约束；
2. **工具定义**（`contract.TOOLS`）：`lceda_nilm_check` / `lceda_nilm_netlist` / `lceda_nilm_rules`；
3. **用户任务**：检查 `tests/fixtures/bad_multiple.json` → 读违规与 fix_hint → 如实汇报。

各家只是线格式不同；适配层保证语义等价。

## 四、证据真实性边界（重要，务必如实表述）

赛事要求"以提交作品时的验证记录为准"。本仓库提供两层证据，**严格区分**：

### 第 1 层：离线回放实测（D1–D7，已完成）
- 工具调用按各家**真实线格式**书写，经**真实适配器**解析为统一 IR；
- 工具执行**真实调用** `lceda_nilm` 规则引擎（`load_netlist` + `run_checks`）；
- 闭环**真实成立**：违规工程退出码 1（违规 R2/R3/R4，带 fix_hint）→ 合规工程退出码 0；
- 结果：10 家 × 7 维全部 PASS，退出码序列一致 `[1, 0]`。
- 这验证的是**协议兼容 + 工具契约兼容 + 闭环语义兼容**。

> 注意：回放中的"模型决定调用哪个工具"是**录制轨迹**，不是 LLM 在线推理（当前环境无 API Key，绝不伪造在线返回）。

### 第 2 层：真实模型会话运行（D8，已完成 5 家）
不依赖 API Key：在 WorkBuddy 切换会话模型后跑同一任务，`scripts/prove_model_run.py`
记录会话环境里的模型身份与真实工具闭环输出，生成 `demo/<厂商key>_run_evidence.json`。
矩阵按身份证据强度分四级：

| 等级 | 含义 | 当前 |
| --- | --- | --- |
| `RUN-PROVED` | 环境自动检出模型身份（`model_id_matched=true`）+ 闭环 `[1,0]` | DeepSeek `deepseek-v4.1-flash`、通义 Qwen4-Max `custom-local:qwen4-max`、智谱 GLM `glm-5.3-flash`、Moonshot Kimi `kimi-k2.8-preview`、腾讯混元 `hy4flash` |
| `RUN-CLAIMED` | 闭环真实但环境无标识，身份靠 `*_session_statement.json` 声明 | 首次 Qwen 取证（历史证据，保留不覆盖） |
| `READY` | 配置了厂商 API Key，尚未实测在线调用 | 无 |
| `NO-KEY` | 未实测，**不伪造** | 其余 5 家 |

- DeepSeek：会话 `6171f261…`，退出码 `[1,0]`，证据 `demo/deepseek_run_evidence.json`；
- 通义 Qwen4-Max：会话 `eff6275b…`，退出码 `[1,0]`，证据 `demo/qwen_run_evidence.json`；
  该会话还自主完成"读契约 → 手动跑违规/合规检查 → 按 fix_hint 分析"的工具闭环，证据更强；
- 智谱 GLM：会话 `354b2e45…`，退出码 `[1,0]`，证据 `demo/glm_run_evidence.json`；
- Moonshot Kimi：退出码 `[1,0]`，证据 `demo/kimi_run_evidence.json`；
- 腾讯混元：会话标识 `hy4flash`，厂商 key=hunyuan，用 `--identity-key hy4` 解耦匹配，
  证据如实记录环境原值，退出码 `[1,0]`，证据 `demo/hunyuan_run_evidence.json`；
- 五家违规项完全一致（R2/R3/R4），`project` 标签均跟随厂商，无跨厂商残留，直接佐证同一任务跨模型一致性。

> **豆包案例（2026-12-10，诚实边界示范）**：豆包 agent 的会话环境只有 `OLLAMA_*` 变量、没有
> `CODEBUDDY_CURRENT_MODEL_ID`，取证脚本如实记 `model_id_matched=false`。该次闭环 `[1,0]`
> 真实成立（违规 R2/R3/R4 → 修正 → 全绿），但模型身份无法自证，因此 **不标 `RUN-PROVED`**，
> 矩阵 D8 保持 `NO-KEY`。原始闭环记录保留在 `demo/doubao_loop_only_evidence.json`
> （文件名刻意不匹配 `*_run_evidence.json`，不参与矩阵识别），待该模型在能检出身份的会话
> 重跑后再升级。宁可少一家，也不在证据链里塞入无法自证的主张。

### 第 3 层：在线调用实测（可选，填 Key 后补）
- `model_adapter/live.py` 用标准库实现三类协议的真实 HTTP 调用；
- 未填 Key 时返回 `SKIP`，**明确标注未实测**；
- 填 Key 后运行 `python -m model_adapter live <厂商>` 即可补真实在线证据。

### 附：在线 API 验证脚本（有 Key 时补充证据）

`scripts/verify_openai.py` / `verify_anthropic.py` / `verify_doubao.py` / `verify_gemini.py`
提供真实 HTTP 在线闭环验证（请求 → 解析 tool_call → 真实执行 → 结果回灌），
产出 `LIVE-VERIFIED` 证据。它与本文件的 `RUN-PROVED`（会话身份）是两种不同强度的证据，
**不混入 D8 矩阵**；无 Key 时明确 `SKIP`、不伪造。详见 `docs/VENDOR_VERIFY.md`。

## 五、复现命令

```bash
# 1. 列出 10 家厂商与协议族、Key 就绪状态
python -m model_adapter providers

# 2. 打印模型无关 System Prompt
python -m model_adapter prompt 2>/dev/null || python -m model_adapter prompt

# 3. 跑 10 家离线闭环回放（违规→修正→全绿）
python -m model_adapter replay

# 4. 生成兼容性矩阵 + JSON 证据
python -m model_adapter matrix --out docs/COMPAT_MATRIX.md --evidence demo/cross_model_evidence.json

# 5. （可选，填 Key 后）某厂商真实在线调用
export DEEPSEEK_API_KEY=sk-xxx
python -m model_adapter live deepseek 2>/dev/null || python -m model_adapter live deepseek

# 6. 单元测试
python -m unittest discover -s tests -v
```

产物：
- `docs/COMPAT_MATRIX.md` — 可提交的兼容性矩阵（10 家 × 8 维）
- `demo/cross_model_evidence.json` — 结构化验证记录（提交时作为"验证记录"证据）

## 六、提交建议（报名填报口径：只填已实测的）

**报名表只填已实测的 5 家**，每家附对应证据文件：

| 报名厂商 | 会话模型标识 | 证据文件 | D8 |
| --- | --- | --- | --- |
| DeepSeek | `deepseek-v4.1-flash` | `demo/deepseek_run_evidence.json` | RUN-PROVED |
| 通义千问 | `custom-local:qwen4-max` | `demo/qwen_run_evidence.json` | RUN-PROVED |
| 智谱 GLM | `glm-5.3-flash` | `demo/glm_run_evidence.json` | RUN-PROVED |
| Moonshot Kimi | `kimi-k2.8-preview` | `demo/kimi_run_evidence.json` | RUN-PROVED |
| 腾讯混元 | `hy4flash`（厂商 key=hunyuan） | `demo/hunyuan_run_evidence.json` | RUN-PROVED |

其余 5 家（OpenAI GPT、豆包、文心一言、Claude、Gemini）**仅作协议兼容性覆盖说明，不宣称已实测模型运行**，
矩阵 D8 如实标 `NO-KEY`；豆包的闭环记录另存 `demo/doubao_loop_only_evidence.json`，不参与矩阵识别。

提交附件：
1. `docs/COMPAT_MATRIX.md`（10 家 × 8 维：5 家 RUN-PROVED、5 家 NO-KEY，离线 7/7 全 PASS）；
2. `demo/cross_model_evidence.json`（每家退出码序列与违规 ID）；
3. 上述 5 份 `demo/*_run_evidence.json`；
4. （可选）任一厂商 API Key 的 `model_adapter live` 在线截图。
