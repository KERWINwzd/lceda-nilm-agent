# 跨模型兼容性矩阵

> 生成方式：`python -m model_adapter matrix` · 协议族 3 类 · 厂商 10 家

## 评测说明

赛事报名页原文：**通过同一任务实测的厂商越多，兼容性加分越多；以提交作品时的验证记录为准。**

本作品是**模型无关的确定性门禁工具**：大模型负责改图，工具负责在交付前做硬件契约自检。
适配层把同一份工具契约渲染成 3 类工具调用协议，覆盖报名填写的 10 家厂商。
所有模型看到的是**同一个任务、同一份工具定义、同一套退出码语义**。

**证据真实性边界**：D1–D7 是离线回放实测——工具调用按各家真实线格式书写并经真实适配器解析，
工具执行调用真实规则引擎（违规工程退出码 1 → 按 fix_hint 修正 → 合规工程退出码 0）。
D8 是分级证据：`RUN-PROVED` = 会话环境自动检出模型身份（model_id_matched=true）；
`RUN-CLAIMED` = 闭环真实执行但环境无模型标识、身份由会话声明存档（`*_session_statement.json`）；
两者都经严格校验（loop_ok + 退出码 [1,0]），`NO-KEY` 表示尚未实测，**不伪造身份**。

## 维度定义

- **D1 工具定义渲染**
- **D2 System Prompt 注入**
- **D3 响应解析**
- **D4 真实工具执行**
- **D5 退出码闭环**
- **D6 fix_hint 可读**
- **D7 工具结果回灌**
- **D8 真实模型运行(PROVED=环境检出/CLAIMED=会话声明)**

## 矩阵

| 厂商 | 模型 | 协议族 | D1 | D2 | D3 | D4 | D5 | D6 | D7 | D8 | 离线分 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| DeepSeek | deepseek-chat | openai | PASS | PASS | PASS | PASS | PASS | PASS | PASS | RUN-PROVED | 7/7 |
| OpenAI GPT | gpt-4o-mini | openai | PASS | PASS | PASS | PASS | PASS | PASS | PASS | NO-KEY | 7/7 |
| 通义千问 Qwen | qwen-plus | openai | PASS | PASS | PASS | PASS | PASS | PASS | PASS | RUN-PROVED | 7/7 |
| 豆包 Doubao | doubao-seed-1-6 | openai | PASS | PASS | PASS | PASS | PASS | PASS | PASS | NO-KEY | 7/7 |
| Kimi | moonshot-v1-8k | openai | PASS | PASS | PASS | PASS | PASS | PASS | PASS | RUN-PROVED | 7/7 |
| 智谱 GLM | glm-4-flash | openai | PASS | PASS | PASS | PASS | PASS | PASS | PASS | RUN-PROVED | 7/7 |
| 混元 Hunyuan | hunyuan-turbo | openai | PASS | PASS | PASS | PASS | PASS | PASS | PASS | RUN-PROVED | 7/7 |
| Claude | claude-3-5-haiku-latest | anthropic | PASS | PASS | PASS | PASS | PASS | PASS | PASS | NO-KEY | 7/7 |
| Gemini | gemini-2.0-flash | gemini | PASS | PASS | PASS | PASS | PASS | PASS | PASS | NO-KEY | 7/7 |
| 文心一言 ERNIE | ernie-4.0-8k | openai | PASS | PASS | PASS | PASS | PASS | PASS | PASS | NO-KEY | 7/7 |

## 协议族覆盖

- `openai`：8 家 — OpenAI function calling 风格（tools=[{type:function,function:{...}}]）
- `anthropic`：1 家 — Anthropic tool_use（content blocks type=tool_use）
- `gemini`：1 家 — Google functionDeclarations（tools=[{function_declarations:[...]}]）

## 一致性证据

- 10 家厂商退出码序列均一致：`[1, 0]`（违规检出 → 修正 → 全绿）
- 离线满分厂商：10/10
- 真实运行·环境检出（RUN-PROVED）：deepseek, qwen, kimi, glm, hunyuan
- 真实运行·会话声明（RUN-CLAIMED）：无
- 同一任务：`check(bad_multiple.json, contract.json)` → 违规 R2/R3/R4 → `check(good.json, contract.json)` → PASS

### 真实运行证据明细

- **DeepSeek** `RUN-PROVED`：模型 `deepseek-v4.1-flash`，会话 `6171f261-e997-47dc-941d-c309a5cee5e2`，取证时间 `2026-12-09T20:37:19.430524+08:00`，证据 `demo/deepseek_run_evidence.json`
- **通义千问 Qwen** `RUN-PROVED`：模型 `custom-local:qwen4-max`，会话 `eff6275b-dea4-43a6-9f3e-31bcd6314b3f`，取证时间 `2026-12-10T18:06:18.352963+08:00`，证据 `demo/qwen_run_evidence.json`
- **Kimi** `RUN-PROVED`：模型 `kimi-k2.8-preview`，会话 `354b2e45-98ef-4bf5-a2ef-48acf2343cb8`，取证时间 `2026-12-10T18:27:33.250174+08:00`，证据 `demo/kimi_run_evidence.json`
- **智谱 GLM** `RUN-PROVED`：模型 `glm-5.3-flash`，会话 `354b2e45-98ef-4bf5-a2ef-48acf2343cb8`，取证时间 `2026-12-10T18:21:55.970143+08:00`，证据 `demo/glm_run_evidence.json`
- **混元 Hunyuan** `RUN-PROVED`：模型 `hy4flash`，会话 `354b2e45-98ef-4bf5-a2ef-48acf2343cb8`，取证时间 `2026-12-10T18:31:36.338235+08:00`，证据 `demo/hunyuan_run_evidence.json`

## 如何补其它厂商的实测证据

两种途径，均无需伪造：

1. **会话接力（推荐，用 WorkBuddy 积分，无需 API Key）**：把会话模型切到目标模型后运行
   `python scripts/prove_model_run.py --expect-model <厂商key>`，产出 `demo/<厂商key>_run_evidence.json`；
   若会话环境含 `CODEBUDDY_CURRENT_MODEL_ID` 则自动识别为 RUN-PROVED；若环境无该变量，
   请同时提供 `demo/<厂商key>_session_statement.json` 声明身份，识别为 RUN-CLAIMED。
   详见 `docs/DEEPSEEK_RUNBOOK.md`。
2. **在线 API（需自备 Key）**：`export DEEPSEEK_API_KEY=sk-xxx` 后
   `python -m model_adapter live deepseek`。

> 生成日期：2026-12-10
