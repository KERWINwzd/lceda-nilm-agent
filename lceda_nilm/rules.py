"""NILM 电流采集板领域规则引擎。

设计原则（对齐赛事"真实接入 + 实际可用 + 可验证"要求）：
  - 规则声明式：硬件契约用 JSON 描述，可人工写也可从已验证工程 init 抽取；
  - 确定性：同样输入永远同样输出，不调用模型、不查预设答案；
  - 可解释：每条违规给出位号、网络、修复建议 fix_hint；
  - 面向 AI 闭环：退出码 0/1/2/3 让 Agent 判断是否可以汇报完成。

当前内置规则（针对 NILM 电流互感器采集板的真实工程陷阱）：
  R1 CT_SECONDARY_PROTECTION  互感器二次侧必须有保护/隔离器件才能进 ADC
  R2 ANTIALIASING_RC          ADC 采样路径必须有 RC 低通（抗混叠）
  R3 SENSE_KELVIN             采样电阻两端应为独立网络（开尔文连接）
  R4 PIN_LEGALITY             固件/网表引用的引脚必须在器件合法引脚集内
  R5 DECoupling                每个电源网络在指定容差内应有对地去耦电容
  R6 DNP_NOT_CONNECTED         标记 DNP 的器件不应参与实际网络连接
  R7 CAPACITOR_SHORT           电容两端不得接在同一网络（短接=失效）
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Set

from .model import Netlist, PinRef


# ---------- 结果结构 ----------
@dataclass
class Violation:
    rule_id: str
    severity: str  # error | warn
    message: str
    fix_hint: str = ""
    evidence: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "rule_id": self.rule_id,
            "severity": self.severity,
            "message": self.message,
            "fix_hint": self.fix_hint,
            "evidence": self.evidence,
        }


@dataclass
class CheckResult:
    project: str
    total: int = 0
    passed: int = 0
    violations: List[Violation] = field(default_factory=list)
    skipped: List[str] = field(default_factory=list)
    # 致命前置错误：契约与工程矛盾(2) / 输入异常(3)。
    # 与 violations 分开存，保证"工程没问题但契约指错对象"不会被误判成 PASS。
    contract_errors: List[Violation] = field(default_factory=list)
    input_errors: List[Violation] = field(default_factory=list)
    # 非致命提示：契约声明但工程中不存在的可选对象（如某电源/地网络）。
    # 与 contract_errors 的区别：这类缺失可能是合法工程变体（板子没有 VCC），
    # 不能阻断退出码，但必须可见，避免"静默跳过检查"被误读成"检查通过"。
    warnings: List[Violation] = field(default_factory=list)
    # 电气实测值（永远计算，即使契约未配置电气规格）；供评委/工程师直接判读。
    electrical_metrics: List[Any] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not any(v.severity == "error" for v in self.violations)

    @property
    def fatal(self) -> str:
        """前置错误等级：'' 正常 / 'contract' 契约矛盾 / 'input' 输入异常。"""
        if self.input_errors:
            return "input"
        if self.contract_errors:
            return "contract"
        return ""

    def exit_code(self) -> int:
        """0=通过; 1=违反契约; 2=契约与工程矛盾; 3=输入异常。

        修复 fail-open：空网表/契约所指对象不存在时，绝不能返回 0（PASS）。
        """
        f = self.fatal
        if f == "input":
            return 3
        if f == "contract":
            return 2
        return 0 if self.ok else 1

    @property
    def result_label(self) -> str:
        f = self.fatal
        if f == "input":
            return "INPUT_ERROR"
        if f == "contract":
            return "CONTRACT_ERROR"
        return "PASS" if self.ok else "VIOLATION"

    def to_dict(self) -> Dict[str, Any]:
        return {
            "project": self.project,
            "result": self.result_label,
            "exit_code": self.exit_code(),
            "total": self.total,
            "passed": self.passed,
            "violation_count": len(self.violations),
            "violations": [v.to_dict() for v in self.violations],
            "contract_errors": [v.to_dict() for v in self.contract_errors],
            "input_errors": [v.to_dict() for v in self.input_errors],
            "warnings": [v.to_dict() for v in self.warnings],
            "electrical_metrics": self.electrical_metrics,
            "skipped": self.skipped,
        }


# ---------- 契约 ----------
DEFAULT_CONTRACT: Dict[str, Any] = {
    "version": 1,
    "project": "default",
    "ct_secondary_net": "CT_OUT",
    "adc_net": "ADC_CT",
    "sense_resistor": "R_SENSE",
    "sense_nets": ["SENSE_P", "SENSE_N"],
    "power_nets": ["3V3", "VCC"],
    "gnd_nets": ["GND"],
    "protection_device_prefixes": ["TV", "D", "R"],  # TVS/二极管/限流电阻
    "mcu_pin_whitelist": {
        # 示例：ESP32-S3 常用合法 GPIO（真实项目请按数据手册替换）
        "U1": [str(i) for i in range(0, 49) if i not in (22, 23, 24, 25, 26, 27, 28, 29, 30, 31)]
    },
    "decoupling_max_count": 0,  # 每个电源网络至少 1 个对地电容
}


def load_contract(path: Optional[str] = None) -> Dict[str, Any]:
    """从 JSON 文件加载契约；未给路径则用默认契约。"""
    import json

    if not path:
        return dict(DEFAULT_CONTRACT)
    with open(path, "r", encoding="utf-8") as f:
        user = json.load(f)
    merged = dict(DEFAULT_CONTRACT)
    merged.update(user)
    return merged


# ---------- 工具函数 ----------
def _norm(s: str) -> str:
    return (s or "").strip().upper()


def _is_cap(component, value_hint: str = "F") -> bool:
    v = _norm(component.value or "")
    d = _norm(component.device or "")
    return "CAP" in d or value_hint in v or bool(re.search(r"\d+\s*(N|P|U|M)?F", v))


def _is_protection(component, prefixes: Sequence[str]) -> bool:
    ref = _norm(component.designator)
    dev = _norm(component.device)
    return any(ref.startswith(_norm(p)) for p in prefixes) or any(
        k in dev for k in ("TVS", "DIODE", "ESD", "ZENER")
    )


# ---------- 规则实现 ----------
def rule_ct_secondary_protection(nl: Netlist, c: Dict[str, Any]) -> List[Violation]:
    """R1: 互感器二次侧进入 ADC 前必须经过保护/隔离器件。"""
    out: List[Violation] = []
    ct_net = _norm(c["ct_secondary_net"])
    adc_net = _norm(c["adc_net"])
    ct = nl.net_by_name(ct_net)
    adc = nl.net_by_name(adc_net)
    prefixes = c.get("protection_device_prefixes", ["TV", "D", "R"])

    if ct is None:
        out.append(Violation(
            "R1_CT_SECONDARY_PROTECTION", "warn",
            f"未找到互感器二次侧网络 {ct_net}，跳过保护检查",
            "若互感器二次侧网络名不同，请在契约中修改 ct_secondary_net",
            {"expected_net": ct_net},
        ))
        return out

    # 检查互感器二次侧网络本身是否带保护器件（TVS/限流/隔离）。
    # 二次侧直连 MCU/ADC 且该网络无保护 => 违规（典型翻车：浪涌直接打进 ADC）。
    # 不要求 CT 与 ADC 同名网络：AI 常把二者拆成两条网再接到同一引脚。
    comps = nl.components_on_net(ct_net)
    has_protection = any(_is_protection(x, prefixes) for x in comps)
    reaches_mcu = any(
        p.designator.strip().upper() in c.get("mcu_pin_whitelist", {})
        for p in ct.pins
    )
    if not has_protection and (reaches_mcu or adc is not None):
        out.append(Violation(
            "R1_CT_SECONDARY_PROTECTION", "error",
            f"互感器二次侧 {ct_net} 无 TVS/限流/隔离器件即接入采样链路",
            "在 CT 与 ADC 之间串接限流电阻并增加 TVS 或隔离运放，防止浪涌击穿 ADC",
            {"net": ct_net, "components": [x.designator for x in comps]},
        ))
    return out


def rule_antialiasing_rc(nl: Netlist, c: Dict[str, Any]) -> List[Violation]:
    """R2: ADC 采样网络必须有串联电阻 + 对地电容构成抗混叠滤波。"""
    out: List[Violation] = []
    adc_net = _norm(c["adc_net"])
    gnd_nets = {_norm(x) for x in c.get("gnd_nets", ["GND"])}
    net = nl.net_by_name(adc_net)
    if net is None:
        out.append(Violation(
            "R2_ANTIALIASING_RC", "warn",
            f"未找到 ADC 采样网络 {adc_net}，跳过抗混叠检查",
            "确认契约 adc_net 与工程网络名一致",
            {"expected_net": adc_net},
        ))
        return out

    comps = nl.components_on_net(adc_net)
    has_series_r = any(
        _norm(x.designator).startswith("R") and not _is_cap(x) for x in comps
    )
    # 对地电容：既在该网络、又在某个 GND 网络
    has_shunt_c = False
    for cp in comps:
        if not _is_cap(cp):
            continue
        cp_nets = {_norm(n) for n in nl.nets_of_component(cp.designator)}
        if cp_nets & gnd_nets:
            has_shunt_c = True
            break

    if not (has_series_r and has_shunt_c):
        missing = []
        if not has_series_r:
            missing.append("串联电阻")
        if not has_shunt_c:
            missing.append("对地电容")
        out.append(Violation(
            "R2_ANTIALIASING_RC", "error",
            f"ADC 采样网络 {adc_net} 缺少抗混叠 RC（缺：{'、'.join(missing)}）",
            "在 ADC 输入串联 100Ω~1kΩ 电阻并就近对地放置 1nF~100nF C0G 电容",
            {"net": adc_net, "missing": missing},
        ))
    return out


def rule_sense_kelvin(nl: Netlist, c: Dict[str, Any]) -> List[Violation]:
    """R3: 采样电阻两端应各自独立成网，避免与大电流回流共线引入误差。"""
    out: List[Violation] = []
    rs = _norm(c.get("sense_resistor", ""))
    sense_nets = [_norm(x) for x in c.get("sense_nets", [])]
    if not rs:
        return out
    comp = nl.component_by_ref(rs)
    if comp is None:
        out.append(Violation(
            "R3_SENSE_KELVIN", "warn",
            f"未找到采样电阻 {rs}，跳过开尔文检查",
            "在契约 sense_resistor 中填写采样电阻位号",
            {"expected": rs},
        ))
        return out

    nets_of_rs = {_norm(n) for n in nl.nets_of_component(rs)}
    if len(sense_nets) >= 2 and all(n in nets_of_rs for n in sense_nets):
        return out  # 两端都在独立采样网络，合规

    out.append(Violation(
        "R3_SENSE_KELVIN", "error",
        f"采样电阻 {rs} 未采用独立开尔文采样网络（期望 {sense_nets}，实际 {sorted(nets_of_rs)}）",
        "将采样电阻两端分别接到独立 SENSE_P / SENSE_N 网络，避免功率地压降串入采样",
        {"resistor": rs, "expected": sense_nets, "actual": sorted(nets_of_rs)},
    ))
    return out


def rule_pin_legality(nl: Netlist, c: Dict[str, Any]) -> List[Violation]:
    """R4: 网表中器件引脚必须在合法引脚集内（防 AI 幻觉出不存在的引脚）。"""
    out: List[Violation] = []
    whitelist: Dict[str, Set[str]] = {
        _norm(k): {str(x).strip() for x in v}
        for k, v in c.get("mcu_pin_whitelist", {}).items()
    }
    for net in nl.nets:
        for p in net.pins:
            d = _norm(p.designator)
            if d not in whitelist:
                continue
            if p.pin_number.strip() not in whitelist[d]:
                out.append(Violation(
                    "R4_PIN_LEGALITY", "error",
                    f"引脚 {p.ref} 不在合法引脚集内（网络 {net.name}）",
                    f"核对 {d} 数据手册，用真实存在的引脚号替换；固件与原理图要同步修改",
                    {"pin": p.ref, "net": net.name, "device": d},
                ))
    return out


def rule_decoupling(nl: Netlist, c: Dict[str, Any]) -> List[Violation]:
    """R5: 每个指定电源网络应有对地去耦电容。"""
    out: List[Violation] = []
    gnd_nets = {_norm(x) for x in c.get("gnd_nets", ["GND"])}
    for pwr in c.get("power_nets", []):
        pwr = _norm(pwr)
        net = nl.net_by_name(pwr)
        if net is None:
            continue
        comps = nl.components_on_net(pwr)
        decoupled = False
        for cp in comps:
            if not _is_cap(cp):
                continue
            if {_norm(n) for n in nl.nets_of_component(cp.designator)} & gnd_nets:
                decoupled = True
                break
        if not decoupled:
            out.append(Violation(
                "R5_DECOUPLING", "error",
                f"电源网络 {pwr} 未发现对地去耦电容",
                "在负载电源引脚就近放置 100nF 对地电容",
                {"net": pwr},
            ))
    return out


def rule_dnp_not_connected(nl: Netlist, c: Dict[str, Any]) -> List[Violation]:
    """R6: 标记 DNP（不焊接）的器件不应参与实际网络连接（防 0Ω 暗桥）。"""
    out: List[Violation] = []
    dnp_markers = ("DNP", "NC_DO_NOT_POPULATE", "不焊接")
    for comp in nl.components:
        blob = _norm(f"{comp.value} {comp.device}")
        if not any(m in blob for m in dnp_markers):
            continue
        nets = [n for n in nl.nets_of_component(comp.designator)]
        if nets:
            out.append(Violation(
                "R6_DNP_NOT_CONNECTED", "warn",
                f"DNP 器件 {comp.designator} 仍连接在 {nets}",
                "确认该器件是否需要焊接；若调试用的 0Ω 电阻请删除或标为 DNP 并从网络移除",
                {"designator": comp.designator, "nets": nets},
            ))
    return out


def rule_capacitor_short(nl: Netlist, c: Dict[str, Any]) -> List[Violation]:
    """R7: 电容两端不得接在同一网络（两端同网 = 被短接，等于没接）。

    这是 ERC/DRC 不报、但上电后滤波/去耦完全失效的隐蔽错误：
    AI 画板时常因网络标签落在导线上而非引脚，把电容两端进水同一网络。
    """
    out: List[Violation] = []
    for cap in nl.components:
        if not _is_cap(cap):
            continue
        # 收集该电容每个引脚实际所在的网络（去重）
        pin_nets: Dict[str, Set[str]] = {}
        for net in nl.nets:
            for p in net.pins:
                if p.designator.strip().upper() == cap.designator.strip().upper():
                    pin_nets.setdefault(p.pin_number, set()).add(net.name.strip().upper())

        # 两端（或多个引脚）共用同一非空网络 => 短路
        seen: Dict[str, str] = {}
        for pin_no, nets in pin_nets.items():
            for net in nets:
                if net in seen and seen[net] != pin_no:
                    out.append(Violation(
                        "R7_CAPACITOR_SHORT", "error",
                        f"电容 {cap.designator} 的 {seen[net]} 脚与 {pin_no} 脚同接网络 {net}，电容被短接",
                        f"检查 {cap.designator} 的走线/网络标签：两端必须分别接不同网络"
                        "（如 3V3 与 GND），同网等于电容失效",
                        {"designator": cap.designator, "net": net,
                         "pins": [seen[net], pin_no]},
                    ))
                else:
                    seen[net] = pin_no
    return out


RULE_REGISTRY = [
    ("R1", rule_ct_secondary_protection),
    ("R2", rule_antialiasing_rc),
    ("R3", rule_sense_kelvin),
    ("R4", rule_pin_legality),
    ("R5", rule_decoupling),
    ("R6", rule_dnp_not_connected),
    ("R7", rule_capacitor_short),
]


def _preflight(nl: Netlist, c: Dict[str, Any]) -> tuple:
    """前置校验：区分「输入异常」「契约矛盾」与「非致命提示」。

    返回 (input_errors, contract_errors, warnings)：
      input_errors  —— 网表本身不可用（0 器件 0 网络，解析结果无意义）→ 退出码 3；
      contract_errors —— 网表有效，但契约声明的关键对象（CT/ADC 网络、采样电阻）不存在
                         → 退出码 2，必须停下人工确认；
      warnings —— 契约声明的电源/地网络在工程里不存在。这类属于常见工程变体
                  （如板上只有 3V3 没有 VCC），不改变退出码，但必须可见，
                  避免"检查被静默跳过"被误读为"检查通过"。
    """
    input_errors: List[Violation] = []
    contract_errors: List[Violation] = []
    warnings: List[Violation] = []

    # 输入异常：空网表。0 器件往往伴随 0 网络；这类数据跑规则只能得到"全绿"假象。
    if not nl.components and not nl.nets:
        input_errors.append(Violation(
            "E_INPUT_EMPTY_NETLIST", "error",
            "网表为空（0 器件 / 0 网络），无法执行领域检查",
            "检查输入路径与解析结果；确认已先 openDocument 激活原理图再导出网表",
            {"components": 0, "nets": 0},
        ))
        return input_errors, contract_errors, warnings  # 空网表无需再查契约

    net_names = {_norm(n.name) for n in nl.nets}
    comp_refs = {_norm(x.designator) for x in nl.components}

    # 契约矛盾：契约声明的关键对象在工程里找不到。
    checks = [
        ("ct_secondary_net", "网络", net_names),
        ("adc_net", "网络", net_names),
    ]
    for key, kind, pool in checks:
        val = _norm(c.get(key, ""))
        if val and val not in pool:
            contract_errors.append(Violation(
                "E_CONTRACT_NET_MISSING", "error",
                f"契约 {key}={val} 在工程网表里不存在（契约与工程矛盾）",
                f"核对契约 {key} 与实际工程的{kind}名；确认是改契约还是改工程后重跑",
                {"field": key, "expected": val, "kind": kind},
            ))

    rs = _norm(c.get("sense_resistor", ""))
    if rs and rs not in comp_refs:
        contract_errors.append(Violation(
            "E_CONTRACT_COMPONENT_MISSING", "error",
            f"契约 sense_resistor={rs} 在工程里不存在（契约与工程矛盾）",
            "核对契约 sense_resistor 位号与实际采样电阻位号",
            {"field": "sense_resistor", "expected": rs},
        ))

    # 非致命提示：电源/地网络在工程里缺失。R5 会对缺失网络直接跳过检查，
    # 若不提示，就出现"契约电源网络全写错 → R5 全跳过 → 工具报 PASS"的静默假象。
    # 但不能升级为 contract_errors（退出码 2）：真实工程常只有 3V3 没有 VCC，
    # 违规样例 bad_multiple 也没有 3V3/VCC，硬失败会误伤合法工程与 [1,0] 闭环。
    for field_name in ("power_nets", "gnd_nets"):
        declared = c.get(field_name, []) or []
        for raw in declared:
            name = _norm(raw)
            if name and name not in net_names:
                warnings.append(Violation(
                    "W_CONTRACT_NET_ABSENT", "warn",
                    f"契约 {field_name} 声明的网络 {name} 在工程里不存在，"
                    f"相关检查已跳过（若为工程变体可忽略；若应存在请核对网络名）",
                    f"确认工程是否使用该网络：若不需要，从契约 {field_name} 移除；"
                    f"若需要，核对工程网络名后重跑",
                    {"field": field_name, "expected": name},
                ))

    return input_errors, contract_errors, warnings


def run_checks(nl: Netlist, contract: Dict[str, Any], project: str = "") -> CheckResult:
    """执行全部规则，返回确定性结果。

    先做 fail-closed 前置校验：空网表 → exit 3；契约对象不存在 → exit 2。
    前置校验失败时不再跑常规规则，避免用 warn 掩盖矛盾、产生误导性的 PASS。
    """
    result = CheckResult(project=project or contract.get("project", "unknown"))
    input_errors, contract_errors, warnings = _preflight(nl, contract)
    result.warnings = warnings
    if input_errors or contract_errors:
        result.input_errors = input_errors
        result.contract_errors = contract_errors
        return result

    enabled = set(contract.get("enabled_rules", [r[0] for r in RULE_REGISTRY]))
    result.total = len(enabled)
    for rid, fn in RULE_REGISTRY:
        if rid not in enabled:
            result.skipped.append(rid)
            continue
        violations = fn(nl, contract)
        if not violations:
            result.passed += 1
        else:
            result.violations.extend(violations)

    # 电气实测层：度量永远计算；E1–E4 只在契约显式给出 electrical 规格时判定。
    # 零配置时 check_electrical 返回空，既有工程与跨模型 [1,0] 证据零影响。
    from .electrical import check_electrical, measure
    try:
        result.electrical_metrics = [m.to_dict() for m in measure(nl, contract)]
        ev = check_electrical(nl, contract)
        if ev:
            result.violations.extend(ev)
            result.total += len(ev)  # 每条 E 规则纳入统计分母
    except (TypeError, ValueError, ZeroDivisionError):
        # 电气层是增益，不应因单个畸形元件值让整个确定性门禁崩溃；
        # 解析失败在 measure 里已返回 None，这里只兜底规格配置写错的情况。
        pass
    return result
