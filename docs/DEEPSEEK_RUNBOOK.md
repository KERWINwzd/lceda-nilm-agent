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

拿到 DeepSeek 证据后，可把矩阵里 DeepSeek 行的 D8 从 `NO-KEY` 更新为 `RUN-PROVED`（会话接力实测），
并注明证据文件 `demo/deepseek_run_evidence.json`：

```bash
python -m model_adapter matrix --out docs/COMPAT_MATRIX.md --evidence demo/cross_model_evidence.json
```

（更新 D8 需手工编辑 `audit.py` 的 D8 判定或直接在矩阵文档标注；脚本默认只认 API Key 环境变量。）

## 为什么这样算数

赛事加的是"**多模型兼容**"分，核心是证明工具不是只为某一家模型写的。本作品：
- 工具内核完全模型无关（工具定义 + 退出码 + fix_hint）；
- 3 类协议族适配层覆盖 10 家厂商，离线兼容矩阵已全绿；
- DeepSeek 通过 WorkBuddy 会话接力，用同一任务跑出真实运行证据（路径 A/B 二选一或都做）。

一家深度实测 + 十家协议兼容证明，比"十家都浅尝辄止"更有说服力，且积分消耗最小。
