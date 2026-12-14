"""从"已验证合规网表"自动抽取硬件契约基线。

落地动机：__main__.py 的 init 帮助文字早就在说"可从已验证工程抽取基线"，
但实现只写死模板。工程师拿到一块已验证的好板，本应一条命令就能得到契约
初稿，而不是手抄网络名/位号——手抄恰恰是上一轮 fail-closed 修复中
"契约与工程矛盾"漏洞的来源。

推断策略（确定性、可解释、宁缺勿滥）：
  - GND：名字含 GND / AGND / DGND 的网络；
  - 电源：名字含 3V3 / VCC / 5V / VDD / +3V3 的网络；
  - 电流互感器：值或型号含 CT / 互感器 / 变比（x:y）的器件，其所在网络为二次侧；
  - ADC 采样网：与 CT 二次侧通过电阻/保护器件相连的网络，名含 ADC / SENSE 者优先；
  - 采样电阻：跨接两条 SENSE 网、且阻值 < 1Ω 的电阻；
  - MCU 引脚白名单：引脚最多的器件（通常是 MCU）当前实际用到的引脚全集。

每条推断都给出 note，提示人工复核；推断不到就留空并说明，绝不编造。
"""
from __future__ import annotations

import re
from typing import Any, Dict, List, Tuple

from .model import Netlist


def _norm(s: str) -> str:
    return str(s or "").strip().upper()


def extract_contract(nl: Netlist) -> Tuple[Dict[str, Any], List[str]]:
    """返回 (契约字典, 需要人工复核的说明列表)。"""
    notes: List[str] = []
    names = [_norm(n.name) for n in nl.nets]

    gnd = [n.name for n in nl.nets if re.search(r"(^|[^A-Z])(GND|AGND|DGND|VSS)($|[^A-Z])", _norm(n.name))]
    pwr = [n.name for n in nl.nets
           if re.search(r"(3V3|VCC|5V|VDD|\+3V3|\+5V|1V8)", _norm(n.name))
           and _norm(n.name) not in {_norm(x) for x in gnd}]
    if not gnd:
        notes.append("未识别到 GND 网络，请手工填写 gnd_nets（R2/R5 依赖它判断对地）")
    if not pwr:
        notes.append("未识别到电源网络，请手工填写 power_nets")

    # 电流互感器：值如 "CT 1000:1" 或型号含 CT/互感器
    ct_comps = [c for c in nl.components
                if re.search(r"\bCT\b|互感器|ZMCT|\d+\s*:\s*1", str(c.value) + " " + str(c.device), re.I)]
    ct_net = ""
    if ct_comps:
        ct = ct_comps[0]
        ct_nets = nl.nets_of_component(ct.designator)
        # 二次侧通常不是电源网；取第一个非电源网络
        cand = [n for n in ct_nets if _norm(n) not in {_norm(x) for x in pwr}]
        if cand:
            ct_net = cand[0]
        notes.append(f"推断 CT 二次侧 {ct_net}（来自 {ct.designator}={ct.value}），请核对")
    else:
        notes.append("未识别到电流互感器，ct_secondary_net 留空；非 NILM 板可删除该规则")

    # ADC 网：与 CT 二次侧同接一个无源器件的网络，名含 ADC 优先
    adc_net = ""
    if ct_net:
        linked: List[str] = []
        for comp in nl.components:
            nets = {_norm(n) for n in nl.nets_of_component(comp.designator)}
            if _norm(ct_net) in nets and len(nets) >= 2:
                linked.extend(n for n in nets if n != _norm(ct_net) and n not in {_norm(x) for x in gnd})
        for n in dict.fromkeys(linked):
            if "ADC" in n or "SENSE" in n:
                adc_net = n
                break
        if not adc_net and linked:
            adc_net = linked[0]
        if adc_net:
            notes.append(f"推断 ADC 采样网 {adc_net}，请核对")

    # 采样电阻：必须是「电阻」且跨接两条 SENSE 网，或位号含 SENSE/RS。
    # 关键：MCU 也同时接在 SENSE_P/SENSE_N 上，但绝不是采样电阻——
    # 早期版本只按"跨两网"判断，误把 U1 抽成采样电阻，已加器件类型约束。
    from .electrical import parse_resistance, parse_capacitance

    def is_resistor(comp) -> bool:
        ref = comp.designator.upper()
        blob = f"{comp.device} {comp.value}".upper()
        if "RES" in blob or ref.startswith("R"):
            return True
        # 值能解析成电阻、且不是电容，才当作电阻（避免把 MCU 型号误判）
        return (parse_resistance(comp.value) is not None
                and parse_capacitance(comp.value) is None)

    sense_nets = [n for n in names if "SENSE" in n or "SHUNT" in n]
    sense_resistor = ""
    candidates = []
    for comp in nl.components:
        if not is_resistor(comp):
            continue
        nets = {_norm(n) for n in nl.nets_of_component(comp.designator)}
        hit = [n for n in nets if n in sense_nets]
        if len(hit) >= 2:
            r = parse_resistance(comp.value)
            # 采样电阻通常远小于 1Ω；无值也接受但降权
            score = (0 if (r is not None and r < 1.0) else 1,
                     0 if "SENSE" in _norm(comp.designator) else 1)
            candidates.append((score, comp.designator, r))
    if candidates:
        candidates.sort()
        sense_resistor = candidates[0][1]
    if not sense_resistor:
        for comp in nl.components:
            if ("SENSE" in _norm(comp.designator) or comp.designator.upper().startswith("RS")) \
                    and is_resistor(comp):
                sense_resistor = comp.designator
                break
    if sense_resistor:
        notes.append(f"推断采样电阻 {sense_resistor}，请核对阻值与开尔文连接")
    else:
        notes.append("未识别到采样电阻，请手工填写 sense_resistor")

    # MCU 白名单：实际引脚最多的器件（按连接到它的引脚数）
    pin_count: Dict[str, int] = {}
    for net in nl.nets:
        for p in net.pins:
            pin_count[p.designator] = pin_count.get(p.designator, 0) + 1
    whitelist: Dict[str, List[str]] = {}
    if pin_count:
        mcu = max(pin_count, key=lambda k: pin_count[k])
        used = sorted({p.pin_number for net in nl.nets for p in net.pins
                       if p.designator == mcu},
                      key=lambda x: (not x.isdigit(), int(x) if x.isdigit() else x))
        whitelist[mcu] = used
        notes.append(f"推断主器件 {mcu}，引脚白名单取当前实际使用的 {len(used)} 个脚；"
                     "若后续新增引脚请按数据手册扩充")

    contract: Dict[str, Any] = {
        "version": 1,
        "project": "extracted-from-netlist",
        "ct_secondary_net": ct_net,
        "adc_net": adc_net,
        "sense_resistor": sense_resistor,
        "sense_nets": [n for n in names if "SENSE" in n][:2],
        "power_nets": pwr,
        "gnd_nets": gnd,
        "protection_device_prefixes": ["TV", "D", "R"],
        "mcu_pin_whitelist": whitelist,
    }
    return contract, notes
