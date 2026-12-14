# 厂商在线验证脚本（OpenAI / Claude / 豆包 / Gemini）

> 用途：给**有 API Key**的评测者或使用者一条命令，验证某家模型的工具调用协议能否被正确解析、
> 工具能否真实执行、结果能否回灌。与 `prove_model_run.py` 是**互补关系，不要混用**。

## 一、两种取证方式对比

| 脚本 | 取证原理 | 证据等级 | 需要什么 | 证明什么 |
| --- | --- | --- | --- | --- |
| `prove_model_run.py` | WorkBuddy 会话接力：在当前模型会话里跑闭环 | `RUN-PROVED`（环境检出身份） | WorkBuddy 界面切模型 | 该模型会话能驱动本 Skill |
| `verify_vendor.py` | 独立进程 + 厂商 API：真实 HTTP 调用 | `LIVE-VERIFIED`（在线协议闭环） | 该厂商 API Key | 该厂商线格式能解析、驱动真实工具、结果可回灌 |

**关键边界**：二者都是真实证据，但强度维度不同。在线 API 的 Key 只能证明"调用了这家 API"，
不能证明"WorkBuddy 会话由这家驱动"；所以 `LIVE-VERIFIED` **不混入 D8（真实模型运行）矩阵**，
作为独立附件提交。无 Key 时脚本明确 `SKIP`，不联网、不伪造。

## 二、四家入口

| 厂商 | 脚本 | Key 环境变量 | 默认模型 | 特殊注意 |
| --- | --- | --- | --- | --- |
| OpenAI GPT | `python scripts/verify_openai.py` | `OPENAI_API_KEY` | `gpt-4o-mini` | 标准 function calling |
| Anthropic Claude | `python scripts/verify_anthropic.py` | `ANTHROPIC_API_KEY` | `claude-3-5-haiku-latest` | `tool_use` content block，非 OpenAI 格式 |
| 字节豆包 | `python scripts/verify_doubao.py` | `ARK_API_KEY` | `doubao-seed-1-6` | **火山方舟 model 必须填推理接入点 ID（`ep-...`）**，用 `--model` 覆盖 |
| Google Gemini | `python scripts/verify_gemini.py` | `GEMINI_API_KEY` | `gemini-2.0-flash` | `functionDeclarations`，Key 走 query 参数 |

## 三、在线闭环三步（全部真实执行）

1. **第一次请求**：同一份 System Prompt + 同一份工具定义 + 同一任务
   （`check tests/fixtures/bad_multiple.json`）；
2. **解析 tool_call**：按该厂商线格式解析出 `lceda_nilm_check` 调用（若无调用 → `NO_TOOL_CALL`）；
3. **真实执行 + 回灌**：工具真实调用 `load_netlist` + `run_checks`，
   把结果按该厂商格式回灌 → 第二次请求 → 取模型最终结论。

无 Key 时：只跑离线协议回放（真实规则引擎，`[1,0]` 闭环），在线段标 `SKIP`，退出码仍为 0。

## 四、直接运行

```bash
# 无 Key：离线回放，明确 SKIP
python scripts/verify_openai.py --offline-only --out demo/openai_verify_evidence.json

# 有 Key：真实在线闭环
OPENAI_API_KEY=sk-xxx python scripts/verify_openai.py

# 豆包（必须指定接入点 ID）
ARK_API_KEY=xxx python scripts/verify_doubao.py --model ep-2024xxxx-xxxxx

# 通用入口（任意厂商 key）
python scripts/verify_vendor.py --provider gemini
```

## 五、证据字段与等级

产物：`demo/<厂商key>_verify_evidence.json`，关键字段：

- `key_ready`：Key 是否已配置（不记录 Key 本身）；
- `offline`：离线闭环结果（`exit_sequence`、`loop_ok`、`violation_ids`）；
- `online.status`：`SKIP` / `NO_TOOL_CALL` / `TOOL_EXECUTED` / `VERIFIED` / `HTTP_ERROR`；
- `online.exit_code`、`online.violation_ids`：真实工具输出；
- `online.roundtrip_ok`：结果是否成功回灌并取得模型结论。

退出码：`0` = 离线闭环成立且在线未出错（含 SKIP）；`1` = 离线失败或在线报错；`2` = 未知厂商。

## 六、提交建议

1. 默认提交"已实测 5 家 + 10 家协议覆盖"（见 `docs/CROSS_MODEL.md`）；
2. 若评测者提供了 Key 并跑出 `online.status=VERIFIED`，可把对应 `*_verify_evidence.json`
   作为**补充证据**附上，标注 `LIVE-VERIFIED`；
3. 不要把 `LIVE-VERIFIED` 伪装成 `RUN-PROVED` 或在线厂商数统计——证据强度不同，混用会削弱可信度。

## 七、测试

```bash
python -m unittest tests.test_vendor_verify -v
```

覆盖：四家入口离线闭环、无 Key 诚实 SKIP（不发网络请求）、三类协议回灌 body 构造。
