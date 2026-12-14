# 电气参数层使用说明

## 为什么需要它

R1–R7 是**拓扑规则**：回答"这个元件有没有、接得对不对"。它们看不出参数错。

一个真实例子：AI 把 3V3 的去耦电容从 `100nF` 写成 `1pF`。

- R5 检查"电源网络上有没有对地电容" → 有 → PASS；
- 实际板上电后 1pF 根本不能去耦，ADC 读数乱跳。

电气参数层从网表里的真实元件值计算出物理量，把这类"拓扑合规、电气失效"的错误
也纳入闭环。

## 两条使用路径

### 路径 A：零配置实测（任何板都能跑）

```bash
python -m lceda_nilm electrical <网表.json>
```

无需契约、无需 electrical 段。输出所有能算出来的量：

```
抗混叠串联电阻      470 Ω       来自 R1=470R
抗混叠对地电容      1e-08 F     来自 C1=10nF
抗混叠截止频率 fc   3.386e+04 Hz  fc = 1/(2πRC)
采样电阻阻值        0.1 Ω       来自 R_SENSE=0.1R
电流互感器变比      1000 :1     来自 CT1=CT 1000:1
去耦电容 C2 (3V3)  1e-07 F     来自 C2=100nF
提示：契约未配置 electrical 规格，仅实测不判定。
```

退出码永远 0（只测量不判定）。加 `--format json` 得到结构化数据，便于脚本消费。

### 路径 B：带规格判定（E1–E4）

在契约里加 `electrical` 段，见 `examples/electrical-contract.json`：

```json
{
  "electrical": {
    "signal_bandwidth_hz": 1000,
    "sample_rate_hz": 100000,
    "max_current_a": 2,
    "sense_resistor_rated_w": 1,
    "adc_fullscale_v": 1.0,
    "primary_max_a": 2,
    "decoupling_min_f": 1e-8,
    "decoupling_max_f": 1e-5
  }
}
```

然后：

```bash
# 单独看电气
python -m lceda_nilm electrical <网表.json> --contract examples/electrical-contract.json
# 或并入完整 check（R1–R7 + E1–E4 一起，退出码统一）
python -m lceda_nilm check <网表.json> --contract examples/electrical-contract.json
```

违规时退出码 1，给出 `fix_hint`，Agent 可按既有闭环继续自修复。

## 规则与公式

| 规则 | 公式 | 触发条件 | 修复方向 |
| --- | --- | --- | --- |
| E1_ANTIALIAS_BANDWIDTH / NYQUIST | `fc=1/(2πRC)` | `fc < signal_bandwidth_hz` 或 `fc > sample_rate_hz/2` | 调整串联 R 或对地 C |
| E2_SENSE_POWER | `P=I²R` | `P > sense_resistor_rated_w` | 降阻 / 加大封装 |
| E2_SENSE_BURDEN_V | `V=IR` | `V > adc_fullscale_v` | 降阻 / 调前端增益 |
| E3_DECOUPLING_TOO_SMALL / LARGE | 逐网解析容值 | 超出 `[decoupling_min_f, decoupling_max_f]` | 换成常用 100nF |
| E4_CT_BURDEN_V | `V=(I/N)·R_burden` | `V > adc_fullscale_v` | 减小 CT burden 电阻 / 增大变比 |

**注意 E4 用的是 CT 二次侧负载电阻**（接在 `ct_secondary_net` 与 `adc_net` 之间的电阻，
本工程为 R1=470Ω），**不是电流采样电阻** R_SENSE=0.1Ω。这两者物理角色不同。

规格值来源必须是真实设计参数（采样率、最大电流、CT 变比、ADC 满量程），
不是拍脑袋。契约本身写错也会被规则抓出——开发时就发现示例契约的
`primary_max_a=20` 对应 9.4V burden 远超 1V 满量程，改正为 2A 才自洽。

## 元件值解析（IEC 60062）

| 写法 | 解析结果 |
| --- | --- |
| `470R` / `1R5` / `0R1` | 470Ω / 1.5Ω / 0.1Ω |
| `4k7` / `1k` / `2M2` | 4700Ω / 1000Ω / 2.2MΩ |
| `10mR` | 0.01Ω（小写 m = 毫，1e-3） |
| `10MR` | 10MΩ（大写 M = 兆，1e6，与上面差 1e9 倍） |
| `10nF` / `100nF` / `1µF` | 10nF / 100nF / 1µF |
| `2u2` / `100p` / `0.1uF` | 2.2µF / 100pF / 100nF |

解析不出来返回 `None`，跳过该度量，**绝不猜测、绝不当作 0**。

## 兼容性保证

- 零配置（契约无 `electrical` 段）时 `check_electrical()` 返回空列表，
  既有工程、5 家模型 `[1,0]` 证据、quick_demo 全部零影响；
- 电气违规作为额外 `violations` 并入 `CheckResult`，走同一退出码与报告通道；
- 实测值写入报告的 `electrical_metrics` 字段（JSON/MD/HTML 均可见）。
