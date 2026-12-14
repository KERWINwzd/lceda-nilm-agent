---
name: lceda-nilm-guard
description: NILM（非侵入式负荷监测）电流采集板的嘉立创EDA硬件契约自检 Skill。当 AI Agent 用嘉立创 EDA CLI/API 生成或修改 .eprj3 电流采样工程后，本 Skill 在交付前做确定性领域门禁检查：互感器隔离保护、抗混叠RC、开尔文采样、引脚合法性、电源去耦。防止 ERC/DRC 全绿但上电翻车。触发词：NILM、电流互感器采集板、CT采样、嘉立创EDA自检、硬件契约、AI画板检查。
---

# lceda-nilm-guard — NILM 采集板硬件契约门禁

面向"AI 用嘉立创 EDA 画电流采集板"场景的确定性兜底 Skill。
大模型负责理解和改图，本 Skill 负责在交付前拦住那些 **ERC/DRC 全绿、上电才暴露** 的领域陷阱。

## 为什么需要它

电流互感器（CT）采样板有几个通用 EDA 检查管不到的死角：
- 二次侧没加 TVS/限流，浪涌直接打进 ADC；
- ADC 输入没做抗混叠 RC，谐波特征被噪声污染（NILM 研究的致命伤）；
- 采样电阻没做开尔文连接，功率地压降串入采样值；
- AI 幻觉出芯片根本不存在的引脚号（如 ESP32-S3 的 GPIO22）；
- 电源引脚旁边忘了去耦电容。
这些都不会触发 ERC/DRC 报错，但会让板子变成废板。

## 工作方式（Agent 闭环）

```
AI 改完 .eprj3 → 调用本 Skill 的 check → 读退出码
  ├─ 0 (PASS)        → 可以汇报完成
  ├─ 1 (VIOLATION)   → 按返回的位号/网络/fix_hint 修正，再跑
  ├─ 2 (CONTRACT)    → 契约与工程矛盾，停下人工确认
  └─ 3 (INPUT)       → 文件/环境问题，检查路径
```

## 用法

```bash
# 1. 生成契约基线：推荐从已验证好板自动抽取，避免手抄网络名/位号出错
python -m lceda_nilm init --from-netlist verified_good.json --out hardware-contract.json
# 或只用模板：python -m lceda_nilm init --out hardware-contract.json

# 2. 从嘉立创 EDA 会话读取真实网表（必须先 lceda-pro activate + 打开工程）
python -m lceda_nilm netlist --out netlist.json

# 3. 执行门禁检查（JSON / Markdown / HTML 三种报告）
python -m lceda_nilm check netlist.json --contract hardware-contract.json --format md

# 4.（可选）电气参数实测：R1–R7 只查拓扑，这一步查参数值对不对
python -m lceda_nilm electrical netlist.json
# 契约加 electrical 规格段后，E1–E4 会把参数错误也变成退出码 1 + fix_hint
```

退出码即门禁结论，可直接被 Agent / CI 消费。
`init --from-netlist` 的推断结果必须人工复核后再使用。

## 内置规则（共 7 条，R1–R7）

| 规则 | 检查内容 |
| --- | --- |
| R1 | CT 二次侧必须有 TVS/限流/隔离才进采样链 |
| R2 | ADC 采样网络必须有 RC 低通（抗混叠） |
| R3 | 采样电阻两端必须是独立开尔文网络 |
| R4 | 引脚必须在器件合法引脚集内 |
| R5 | 每个电源网络必须有对地去耦电容 |
| R6 | DNP 器件不应参与实际网络连接 |
| R7 | 电容两端不得接在同一网络（等价被短接） |

### 电气参数规则（E1–E4，可选，需契约配置 electrical 段）

上面 7 条只看拓扑：AI 把去耦写成 `1pF` 仍会放行。`electrical` 子命令解析真实
元件值（`470R`/`4k7`/`10nF`/`0.1R`）算出物理量，把"参数错"也纳入闭环：

| 规则 | 计算 | 抓什么 |
| --- | --- | --- |
| E1 | `fc=1/(2πRC)` | 抗混叠 fc 越界（低于带宽 / 高于 Nyquist） |
| E2 | `P=I²R`、`V=IR` | 采样电阻烧毁 / ADC 削顶 |
| E3 | 逐网解析容值 | `1pF` 占位去耦电容 |
| E4 | `V=(I/N)·R_burden` | CT 一次大电流时 ADC 超量程 |

**零配置时只实测不判定**，不改变既有退出码语义。规格样例见
`examples/electrical-contract.json`，完整说明见 `docs/ELECTRICAL.md`。

## 接入方式

- **CLI 模式**：`lceda-pro invoke` 调用 `eda.sch_Netlist.getNetlist('JLCEDA')` 读真实网表（见 `references/cli-recipes.md`）。
- **离线模式**：直接解析 `.eprj3` 工程目录的 JSONL 行，无需登录 ED A账号，评委可离线复现。
- **MCP 模式**：`lceda-pro --mcp stdio` 提供标准 MCP 服务，任意 Agent 可接入（见 README）。

## 边界

- 本 Skill 做确定性规则检查，**不替代** EDA 原生 ERC/DRC，也不做仿真。
- 温升、采样噪声、保护动作速度等需样机实测，不在检查范围。
- 契约里的引脚白名单、网络名需按你的实际工程填写，默认契约只是模板。
