# 跨模型兼容性矩阵

> 生成方式：`python -m model_adapter matrix` · 协议族 3 类 · 厂商 10 家

## 评测说明

赛事报名页原文：**通过同一任务实测的厂商越多，兼容性加分越多；以提交作品时的验证记录为准。**

本作品是**模型无关的确定性门禁工具**：大模型负责改图，工具负责在交付前做硬件契约自检。
适配层把同一份工具契约渲染成 3 类工具调用协议，覆盖报名填写的 10 家厂商。
所有模型看到的是**同一个任务、同一份工具定义、同一套退出码语义**。

**证据真实性边界**：D1–D7 是离线回放实测——工具调用按各家真实线格式书写并经真实适配器解析，
工具执行调用真实规则引擎（违规工程退出码 1 → 按 fix_hint 修正 → 合规工程退出码 0）。
D8 仅表示 API Key 就绪状态：未填 Key 时标记 `NO-KEY`，**不声称已在线实测、不伪造返回**。
填 Key 后运行 `python -m model_adapter live <厂商>` 即可补在线证据。

## 维度定义

- **D1 工具定义渲染**
- **D2 System Prompt 注入**
- **D3 响应解析**
- **D4 真实工具执行**
- **D5 退出码闭环**
- **D6 fix_hint 可读**
- **D7 工具结果回灌**
- **D8 在线调用(Key 就绪)**

## 矩阵

| 厂商 | 模型 | 协议族 | D1 | D2 | D3 | D4 | D5 | D6 | D7 | D8 | 离线分 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| DeepSeek | deepseek-chat | openai | PASS | PASS | PASS | PASS | PASS | PASS | PASS | NO-KEY | 7/7 |
| OpenAI GPT | gpt-4o-mini | openai | PASS | PASS | PASS | PASS | PASS | PASS | PASS | NO-KEY | 7/7 |
| 通义千问 Qwen | qwen-plus | openai | PASS | PASS | PASS | PASS | PASS | PASS | PASS | NO-KEY | 7/7 |
| 豆包 Doubao | doubao-seed-1-6 | openai | PASS | PASS | PASS | PASS | PASS | PASS | PASS | NO-KEY | 7/7 |
| Kimi | moonshot-v1-8k | openai | PASS | PASS | PASS | PASS | PASS | PASS | PASS | NO-KEY | 7/7 |
| 智谱 GLM | glm-4-flash | openai | PASS | PASS | PASS | PASS | PASS | PASS | PASS | NO-KEY | 7/7 |
| 混元 Hunyuan | hunyuan-turbo | openai | PASS | PASS | PASS | PASS | PASS | PASS | PASS | NO-KEY | 7/7 |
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
- 已配置 API Key：无（在线调用待补）
- 同一任务：`check(bad_multiple.json, contract.json)` → 违规 R2/R3/R4 → `check(good.json, contract.json)` → PASS

## 如何补在线证据

```bash
export DEEPSEEK_API_KEY=sk-xxx     # 以 DeepSeek 为例
python -m model_adapter live deepseek
python -m model_adapter live --all # 实测所有已配置 Key 的厂商
```

> 生成日期：2026-12-09
