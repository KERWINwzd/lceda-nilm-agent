"""电气参数解析与实测计算（落地层）。

为什么需要这一层：R1–R7 只回答"拓扑上有没有这个元件"，不回答"这个元件的
参数对不对"。AI 把抗混叠电容写成 ``1pF``、采样电阻写成 ``1R``，R2/R3 依然
判 PASS，但板上电后信号全被滤掉或电阻烧毁。本模块从真实网表里解析元件值，
计算出工程师真正关心的量（截止频率 / 功耗 / 压降 / burden / 去耦容值），
在"契约给出规格"时才升级为违规（E1–E4），否则只输出实测值供人工判读。

设计约束：
  - 只依赖 Python 标准库；不联网、不查器件库、不调用模型；
  - 遵循 IEC 60062 常见写法：470R / 4k7 / 0R1 / 10mR / 1M / 10nF / 2u2 / 100p；
  - 解析不出来返回 None，绝不猜测、绝不当作 0；
  - 度量(measure)永远可用，校验(check_electrical)必须显式配置才生效。
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from .model import Netlist

# IEC 乘数：小写 m 是毫(10^-3)，大写 M 是兆(10^6)，p/n/u 用于电容。
# 大小写敏感：IEC 60062 用小写 m = 毫(1e-3)、大写 M = 兆(1e6)，差 1e9 倍。
_MULT = {
    "p": 1e-12, "n": 1e-9, "u": 1e-6, "µ": 1e-6, "μ": 1e-6,
    "m": 1e-3, "k": 1e3, "K": 1e3, "M": 1e6, "g": 1e9, "G": 1e9,
}


def _multiplier(letter: str) -> Optional[float]:
    if not letter:
        return 1.0
    return _MULT.get(letter)


def parse_resistance(text: Any) -> Optional[float]:
    """把电阻值解析为欧姆。支持 470R / 4k7 / 0R1 / 1k / 10mR / 1M / 2M2。

    返回 None 表示无法解析（调用方必须跳过，不得当作 0 或默认合格）。
    大小写敏感：10mR=0.01Ω，10MR=10MΩ，绝不混用。
    """
    s = str(text if text is not None else "").strip()
    if not s:
        return None
    s = s.replace("Ω", "R").replace("OHMS", "").replace("Ohm", "").replace("ohm", "")
    s = s.replace("OHM", "")
    # 形式一：R 当小数点（4R7=4.7Ω, 0R1=0.1Ω, 1R=1Ω）
    m = re.fullmatch(r"(\d*)[Rr](\d*)", s)
    if m and (m.group(1) or m.group(2)):
        whole = m.group(1) or "0"
        frac = m.group(2) or ""
        return float(whole + ("." + frac if frac else ""))
    # 形式二：数字 + 乘数 + 可选尾数（4k7=4700, 2M2=2.2e6, 10mR=0.01）
    m = re.fullmatch(r"(\d+)([kKmMgG])(\d+)?[Rr]?", s)
    if m:
        mult = _multiplier(m.group(2))
        if mult is None:
            return None
        tail = m.group(3) or ""
        base = float(m.group(1) + ("." + tail if tail else ""))
        return base * mult
    # 形式三：带小数点的普通值（0.1 / 0.1R / 100 / 1.5k）
    m = re.fullmatch(r"(\d*\.?\d+)\s*([kKmMgG])?[Rr]?", s)
    if m:
        mult = _multiplier(m.group(2) or "")
        return float(m.group(1)) * mult if mult is not None else None
    return None


def parse_capacitance(text: Any) -> Optional[float]:
    """把电容值解析为法拉。支持 10nF / 100nF / 2u2 / 1µF / 100p / 0.1uF。

    大小写敏感：小写 m = 毫法(1e-3)，大写 M 在电容里罕见，按兆处理。
    """
    s = str(text if text is not None else "").strip()
    if not s:
        return None
    s = s.replace("μ", "µ")
    # 数字 + 单位(prefix) + 可选尾数：2u2=2.2uF, 10nF=10nF, 100p=100pF
    m = re.fullmatch(r"(\d+)([pnuµmM])(\d+)?[Ff]?", s)
    if m:
        letter = m.group(2)
        mult = _multiplier(letter)
        if mult is None:
            return None
        tail = m.group(3) or ""
        base = float(m.group(1) + ("." + tail if tail else ""))
        return base * mult
    m = re.fullmatch(r"(\d*\.?\d+)\s*([pnuµmM])[Ff]?", s)
    if m:
        mult = _multiplier(m.group(2))
        return float(m.group(1)) * mult if mult is not None else None
    return None


def parse_ct_ratio(text: Any) -> Optional[float]:
    """从 ``CT 1000:1`` / ``1000:1`` 解析电流互感器变比（一次/二次）。"""
    m = re.search(r"(\d+(?:\.\d+)?)\s*:\s*1\b", str(text or ""))
    return float(m.group(1)) if m else None


def _is_cap(component: Any) -> bool:
    blob = f"{component.value} {component.device}".upper()
    return "CAP" in blob or "F" in str(component.value or "").upper()


def _is_res(component: Any) -> bool:
    blob = f"{component.value} {component.device}".upper()
    return "RES" in blob or "R" in str(component.value or "").upper()


@dataclass
class ElectricalMetric:
    """一个实测电气量：名字、实测值、单位、规格上限/下限、判读说明。"""

    name: str
    value: Optional[float]
    unit: str
    detail: str = ""
    ref: str = ""
    formula: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "value": round(self.value, 6) if isinstance(self.value, float) else self.value,
            "unit": self.unit,
            "detail": self.detail,
            "ref": self.ref,
            "formula": self.formula,
        }


def _series_resistor(nl: Netlist, ct_net: str, adc_net: str) -> Optional[Any]:
    """找 CT 二次侧与 ADC 网之间的串联电阻（既有 burden 也有抗混叠作用）。"""
    for comp in nl.components:
        nets = {n.strip().upper() for n in nl.nets_of_component(comp.designator)}
        if ct_net in nets and adc_net in nets and _is_res(comp):
            return comp
    return None


def _shunt_cap(nl: Netlist, adc_net: str, gnd_nets: set) -> Optional[Any]:
    """找 ADC 网对地的电容（抗混叠滤波电容）。"""
    for comp in nl.components:
        if not _is_cap(comp):
            continue
        nets = {n.strip().upper() for n in nl.nets_of_component(comp.designator)}
        if adc_net in nets and nets & gnd_nets:
            return comp
    return None


def measure(nl: Netlist, contract: Dict[str, Any]) -> List[ElectricalMetric]:
    """从网表实测电气量；不依赖契约的 electrical 段，任何板都能跑。"""
    out: List[ElectricalMetric] = []
    up = lambda s: str(s or "").strip().upper()
    adc_net = up(contract.get("adc_net"))
    ct_net = up(contract.get("ct_secondary_net"))
    gnd_nets = {up(x) for x in contract.get("gnd_nets", ["GND"])}
    pwr_nets = [up(x) for x in contract.get("power_nets", [])]

    # --- 抗混叠 RC：fc = 1/(2πRC) ---
    series_r = _series_resistor(nl, ct_net, adc_net) if ct_net and adc_net else None
    shunt_c = _shunt_cap(nl, adc_net, gnd_nets) if adc_net else None
    r_ohm = parse_resistance(series_r.value) if series_r else None
    c_farad = parse_capacitance(shunt_c.value) if shunt_c else None
    if r_ohm is not None:
        out.append(ElectricalMetric("抗混叠串联电阻", r_ohm, "Ω",
                                    f"来自 {series_r.designator}={series_r.value}",
                                    series_r.designator, parse_resistance.__name__))
        # CT burden 电阻：接在 CT 二次侧与 ADC 网之间的那个电阻，
        # 决定一次侧电流换算到 ADC 电压的满量程（不是采样电阻！）
        out.append(ElectricalMetric("CT burden 电阻", r_ohm, "Ω",
                                    f"来自 {series_r.designator}={series_r.value}"
                                    "（CT 二次侧负载）",
                                    series_r.designator, parse_resistance.__name__))
    if c_farad is not None:
        out.append(ElectricalMetric("抗混叠对地电容", c_farad, "F",
                                    f"来自 {shunt_c.designator}={shunt_c.value}",
                                    shunt_c.designator, parse_capacitance.__name__))
    if r_ohm and c_farad and r_ohm > 0 and c_farad > 0:
        fc = 1.0 / (2 * math.pi * r_ohm * c_farad)
        out.append(ElectricalMetric("抗混叠截止频率 fc", fc, "Hz",
                                    "超过 Nyquist 无法抗混叠；过低则衰减有用信号",
                                    f"{getattr(series_r, 'designator', '?')}/"
                                    f"{getattr(shunt_c, 'designator', '?')}",
                                    "fc = 1/(2πRC)"))

    # --- 采样电阻：功耗 P=I²R、压降 V=IR ---
    rs_ref = up(contract.get("sense_resistor"))
    rs = nl.component_by_ref(rs_ref) if rs_ref else None
    rs_ohm = parse_resistance(rs.value) if rs else None
    if rs_ohm is not None:
        out.append(ElectricalMetric("采样电阻阻值", rs_ohm, "Ω",
                                    f"来自 {rs.designator}={rs.value}",
                                    rs.designator, parse_resistance.__name__))

    # --- CT burden：变比 + 采样电阻/串联电阻折算一次侧满量程 ---
    ct = next((x for x in nl.components
               if ct_net in {n.strip().upper() for n in nl.nets_of_component(x.designator)}),
              None)
    ratio = parse_ct_ratio(ct.value) if ct else None
    if ratio is not None:
        out.append(ElectricalMetric("电流互感器变比", ratio, ":1",
                                    f"来自 {ct.designator}={ct.value}",
                                    ct.designator, parse_ct_ratio.__name__))

    # --- 去耦电容：逐电源网络列出容值 ---
    for pwr in pwr_nets:
        for comp in nl.components:
            if not _is_cap(comp):
                continue
            nets = {n.strip().upper() for n in nl.nets_of_component(comp.designator)}
            if pwr in nets and nets & gnd_nets:
                cap = parse_capacitance(comp.value)
                out.append(ElectricalMetric(f"去耦电容 {comp.designator} ({pwr})",
                                            cap, "F",
                                            f"来自 {comp.designator}={comp.value}",
                                            comp.designator, "parse_capacitance"))
    return out


def check_electrical(nl: Netlist, contract: Dict[str, Any]):
    """仅在契约显式给出 electrical 规格时产生违规（E1–E4），否则返回空列表。

    惰性导入 rules.Violation 避免循环依赖（rules 在本模块之后使用 measure）。
    """
    from .rules import Violation

    spec = contract.get("electrical")
    if not isinstance(spec, dict) or not spec:
        return []  # 零配置：只测量，不判定 —— 保护既有工程与闭环证据
    out: List[Violation] = []
    metrics = measure(nl, contract)
    by_name = {m.name: m for m in metrics}
    up = lambda s: str(s or "").strip().upper()

    def error(rule: str, msg: str, hint: str, evidence: Dict[str, Any]) -> None:
        out.append(Violation(rule, "error", msg, hint, evidence))

    # E1：抗混叠 fc 必须落在 [信号带宽, Nyquist] 之间（可由 fc_min/fc_max 直接指定）
    fc = (by_name.get("抗混叠截止频率 fc") or ElectricalMetric("", None, "Hz")).value
    if fc is not None:
        lo = spec.get("fc_min_hz")
        hi = spec.get("fc_max_hz")
        bw = spec.get("signal_bandwidth_hz")
        sr = spec.get("sample_rate_hz")
        if lo is None and bw is not None:
            lo = float(bw)
        if hi is None and sr is not None:
            hi = float(sr) / 2.0
        if lo is not None and fc < float(lo):
            error("E1_ANTIALIAS_BANDWIDTH",
                  f"抗混叠 fc={fc:.1f}Hz 低于有用信号带宽 {float(lo):.1f}Hz，信号会被衰减",
                  f"增大 fc：减小串联电阻或对地电容，使 fc≥{float(lo):.1f}Hz（fc=1/(2πRC)）",
                  {"fc_hz": round(fc, 3), "fc_min_hz": float(lo)})
        elif hi is not None and fc > float(hi):
            error("E1_ANTIALIAS_NYQUIST",
                  f"抗混叠 fc={fc:.1f}Hz 高于 Nyquist 上限 {float(hi):.1f}Hz，无法抑制混叠",
                  f"降低 fc：增大串联电阻或对地电容，使 fc≤{float(hi):.1f}Hz（fc=1/(2πRC)）",
                  {"fc_hz": round(fc, 3), "fc_max_hz": float(hi)})

    # E2：采样电阻功耗与压降不得超过额定值
    rs_ohm = (by_name.get("采样电阻阻值") or ElectricalMetric("", None, "Ω")).value
    if rs_ohm is not None:
        imax = spec.get("max_current_a")
        rated = spec.get("sense_resistor_rated_w")
        vfs = spec.get("adc_fullscale_v")
        if imax is not None:
            p = float(imax) ** 2 * rs_ohm
            v = float(imax) * rs_ohm
            if rated is not None and p > float(rated):
                error("E2_SENSE_POWER",
                      f"采样电阻在最坏电流 {imax}A 下功耗 {p:.3f}W 超过额定 {rated}W，会烧毁",
                      f"降低阻值或换更大封装/额定功率的采样电阻（P=I²R，需 P≤{rated}W）",
                      {"power_w": round(p, 4), "rated_w": float(rated), "current_a": float(imax)})
            if vfs is not None and v > float(vfs):
                error("E2_SENSE_BURDEN_V",
                      f"采样电阻在 {imax}A 下压降 {v:.3f}V 超过 ADC 满量程 {vfs}V，会削顶",
                      f"降低采样电阻阻值或调整前端增益，使 V=IR≤{vfs}V",
                      {"burden_v": round(v, 4), "adc_fullscale_v": float(vfs)})

    # E3：去耦电容容值落在规格区间（抓 1pF 这类占位值）
    cmin = spec.get("decoupling_min_f")
    cmax = spec.get("decoupling_max_f")
    if cmin is not None or cmax is not None:
        for m in metrics:
            if not m.name.startswith("去耦电容") or m.value is None:
                continue
            if cmin is not None and m.value < float(cmin):
                error("E3_DECOUPLING_TOO_SMALL",
                      f"{m.name} 容值 {m.value:.3g}F 小于下限 {float(cmin):.3g}F，去耦无效",
                      f"换成 ≥{float(cmin):.3g}F 的电容（常用 100nF）",
                      {"ref": m.ref, "value_f": m.value, "min_f": float(cmin)})
            elif cmax is not None and m.value > float(cmax):
                error("E3_DECOUPLING_TOO_LARGE",
                      f"{m.name} 容值 {m.value:.3g}F 大于上限 {float(cmax):.3g}F，启动浪涌过大",
                      f"换成 ≤{float(cmax):.3g}F 的电容",
                      {"ref": m.ref, "value_f": m.value, "max_f": float(cmax)})

    # E4：CT 一次侧满量程对应的二次 burden 电压不得超过 ADC 满量程。
    # 物理上决定 burden 的是 CT 二次侧的负载电阻（R1=470R），不是电流采样电阻。
    ratio = (by_name.get("电流互感器变比") or ElectricalMetric("", None, ":1")).value
    burden_r = (by_name.get("CT burden 电阻") or ElectricalMetric("", None, "Ω")).value
    vfs = spec.get("adc_fullscale_v")
    ipri = spec.get("primary_max_a")
    if ratio and vfs is not None and ipri is not None and burden_r is not None:
        v_burden = float(ipri) / ratio * burden_r
        if v_burden > float(vfs):
            error("E4_CT_BURDEN_V",
                  f"CT 一次侧 {ipri}A 时 burden 电压 {v_burden:.3f}V 超过 ADC 满量程 {vfs}V",
                  f"减小 CT burden 电阻或增大 CT 变比，使 (I/N)·R≤{vfs}V",
                  {"burden_v": round(v_burden, 4), "adc_fullscale_v": float(vfs),
                   "ratio": ratio, "burden_ohm": burden_r})
    return out
