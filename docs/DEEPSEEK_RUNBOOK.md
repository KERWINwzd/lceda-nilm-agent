# DeepSeek 模型验证接力手册

> 目标：用**最省的消耗**（WorkBuddy 积分，无需 API Key）拿到"在 DeepSeek 模型上运行本 Skill"的真实证据。
> 赛事原文：通过同一任务实测的厂商越多，兼容性加分越多，以提交时的验证记录为准。

## 背景与诚实边界

- 本作品是**模型无关的确定性门禁工具**：工具定义、退出码、fix_hint 对所有模型一致。
- WorkBuddy 里切换会话模型由用户在界面操作；助手在对话中无法自行切换。
- 因此流程是：**你切到 DeepSeek → 让它跑下面任一条路径 → 产出带 DeepSeek 模型身份的证据**。
- 全程消耗 WorkBuddy 对话积分，**不需要任何厂商 API Key**。

## 路径 A：一条命令取证（最省积分，推荐）

1. 在 WorkBuddy 界面把会话模型切到 **DeepSeek**（在模型选择处选 deepseek）。
2. 切换后，把下面这段话发给 DeepSeek：

```
我在参加嘉立创EDA比赛，需要用你在 DeepSeek 模型下验证一个硬件契约门禁 Skill 的兼容性。
请在当前工作目录 E:/workbuddy/2026-12-08-19-17-51/lceda-nilm-agent 执行：

python scripts/prove_model_run.py --expect-model deepseek --out demo/deepseek_run_evidence.json

执行后，把终端输出原样贴给我，并读取 demo/deepseek_run_evidence.json 里的
model_id_matched 和 exit_sequence 两个字段一起汇报。
```

3. 预期结果：
   - `当前会话模型环境` 里应出现 `deepseek` 字样（`CODEBUDDY_CURRENT_MODEL_ID`）——这是模型身份证据；
   - `model_id_matched: true`；
   - `exit_sequence: [1, 0]`（违规检出 → 修正 → 全绿）。
4. 产出文件：`demo/deepseek_run_evidence.json` ——含模型身份、会话 ID、时间戳、真实工具输出、退出码序列，可直接作为提交证据。

## 路径 B：模型自主调用工具（更强证据，积分消耗略高）

路径 A 的闭环由脚本执行；若要证明"**DeepSeek 自己理解工具契约并调用工具**"，让它按下面步骤走：

切换模型后发给 DeepSeek：

```
请扮演硬件设计 Agent，按 SKILL.md 的闭环规则，用工具完成一次门禁自检：
1. 阅读 SKILL.md，理解 lceda_nilm_check 工具与退出码 0/1/2/3 语义。
2. 运行：python -m lceda_nilm check tests/fixtures/bad_multiple.json --contract tests/fixtures/contract.json --format json
   记录退出码与 violations 的 fix_hint。
3. 按 fix_hint 说明你会怎么改（R2 加抗混叠 RC、R3 开尔文采样、R4 换合法引脚）。
4. 运行：python -m lceda_nilm check tests/fixtures/good.json --contract tests/fixtures/contract.json --format json
   确认退出码变为 0。
5. 把两次退出码、违规项、修复建议整理成一段结论。
```

DeepSeek 的这段真实对话（含它调用工具的命令与结论）截图，就是"模型自主闭环"的最强证据。

## 路径 C：把结果并入矩阵

拿到证据后重跑矩阵即可，`audit.py` 会自动识别 `demo/<厂商key>_run_evidence.json`：
环境检出身份 → `RUN-PROVED`；环境无标识但有 `demo/<厂商key>_session_statement.json` → `RUN-CLAIMED`。

```bash
python -m model_adapter matrix --out docs/COMPAT_MATRIX.md --evidence demo/cross_model_evidence.json
```

无需手工编辑任何代码，也绝不虚报身份等级。

## 为什么这样算数

赛事加的是"**多模型兼容**"分，核心是证明工具不是只为某一家模型写的。本作品：
- 工具内核完全模型无关（工具定义 + 退出码 + fix_hint）；
- 3 类协议族适配层覆盖 10 家厂商，离线兼容矩阵已全绿；
- DeepSeek 通过 WorkBuddy 会话接力，用同一任务跑出真实运行证据（路径 A/B 二选一或都做）。

一家深度实测 + 十家协议兼容证明，比"十家都浅尝辄止"更有说服力，且积分消耗最小。

## 排障：跨模型 agent 环境的 Python 版本差异

不同模型 agent 的执行环境 Python 版本可能不同。本仓库声明支持 **Python 3.9+**。

- **已修复问题**：早期 `lceda_nilm/datasource.py` 在 f-string 的 `{}` 表达式里写了反斜杠
  （`f"...{path.rstrip('/\\')}"`），Python ≤3.11 会报
  `SyntaxError: f-string expression part cannot include a backslash`（PEP 701 仅 3.12+ 支持）。
  通义 agent 首次运行时触发了它。现已改为先算好变量再插值。
- **回归防护**：`tests/test_py_compat.py` 扫描全仓禁止该写法；并用本机 `py -3.10 -m compileall`
  实测全仓在 Python 3.10 可编译。
- 若某模型 agent 仍报语法类错误，请先确认其 Python 版本：
  `python --version`，并优先 `git pull` 拉取最新版本后重试。

## 复用到其它模型（如通义 Qwen）

把模型切到目标厂商后，用对应 key 取证即可（key 见 `model_adapter/providers.py`）：

```bash
python scripts/prove_model_run.py --expect-model qwen --out demo/qwen_run_evidence.json
```

预期：`CODEBUDDY_CURRENT_MODEL_ID` 含 `qwen`、`model_id_matched: true`、退出码 `[1,0]`。
证据文件名必须是 `demo/<厂商key>_run_evidence.json`，矩阵才会自动识别。

### 环境没有模型标识变量怎么办（RUN-CLAIMED）

有些模型 agent 的执行环境**不提供** `CODEBUDDY_CURRENT_MODEL_ID` 等标识变量，
脚本会如实记下 `model_id_matched: false` 并按设计**不伪造**。此时：

- 工具闭环仍是真实执行（退出码 `[1,0]`、违规项完整），这部分证据有效；
- 但模型身份无法从环境自动证明。请在该模型会话中明确说明"本会话由 XX 模型驱动"，
  并把它作为声明存档 `demo/<厂商key>_session_statement.json`（格式参照
  `demo/qwen_session_statement.json`：`kind=model-identity-statement`、`provider_key`、
  `declared_model`、`verbatim_excerpt` 原文摘录）。
- 矩阵审计会据此把该厂商 D8 标为 **`RUN-CLAIMED`**（会话声明身份），与
  **`RUN-PROVED`**（环境自动检出身份）明确区分——两者都算真实跑过闭环，但证据强度不同，绝不混淆。

首次通义 Qwen4-Max 取证即属此类：闭环真实、身份靠会话声明，当时矩阵如实标 `RUN-CLAIMED`（原始证据保留为历史，不覆盖）。

## 厂商 key ≠ 会话模型代号怎么办（--identity-key）

有些厂商的 WorkBuddy 会话标识与厂商 key 不同，例如腾讯混元厂商 key 是 `hunyuan`，
但会话环境里写的是 `hy4flash`。直接 `--expect-model hunyuan` 会误判身份不匹配。
用 `--identity-key` 把"厂商 key（决定证据归属与矩阵识别）"和"会话代号（决定环境匹配）"解耦：

```bash
python scripts/prove_model_run.py --expect-model hunyuan --identity-key hy4 \
  --out demo/hunyuan_run_evidence.json
```

脚本仍**如实记录**环境原值 `CODEBUDDY_CURRENT_MODEL_ID=hy4flash`，证据中同时存
`claimed_model=hunyuan` 与 `identity_key=hy4`，`model_id_matched=true` 由真实环境值匹配得出，不伪造身份。
此路径已有 2 条防回归测试（脚本参数解耦 + 矩阵识别），混元实测为 `RUN-PROVED`。

## 已完成案例（2026-12-10 更新）

| 模型 | 会话标识 | 证据文件 | D8 |
| --- | --- | --- | --- |
| DeepSeek `deepseek-v4.1-flash` | `6171f261…` | `demo/deepseek_run_evidence.json` | RUN-PROVED |
| 通义 Qwen4-Max `custom-local:qwen4-max` | `eff6275b…` | `demo/qwen_run_evidence.json` | RUN-PROVED |
| 智谱 GLM `glm-5.3-flash` | `354b2e45…` | `demo/glm_run_evidence.json` | RUN-PROVED |
| Moonshot Kimi `kimi-k2.8-preview` | 见证据 | `demo/kimi_run_evidence.json` | RUN-PROVED |
| 腾讯混元 `hy4flash`（厂商 key=hunyuan） | 见证据 | `demo/hunyuan_run_evidence.json` | RUN-PROVED |

通义第二次取证已获得环境标识，`model_id_matched=true`，因此从 `RUN-CLAIMED` 升级为 `RUN-PROVED`；
矩阵由 `audit.py` 自动识别，重跑路径 C 的矩阵命令即可，无需手工改代码。
`scripts/prove_model_run.py` 的 `project` 标签按 `--expect-model` 动态生成（GLM/Kimi 取证实测生效，无残留）。
五家违规项完全一致（R2/R3/R4），同一任务跨模型一致性得到直接佐证。
