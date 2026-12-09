"""数据源适配层：把真实工程数据归一化为 Netlist IR。

支持三种来源（对齐赛事"实质接入 CLI 或 .eprj3 工程数据"）：
  1. JLCEDA 网表 JSON        —— lceda-pro CLI getNetlist('JLCEDA') 的返回
     结构（权威字段来自 doc api）：components[].{designator,properties,pins[{pinNumber}]}
     连接关系在 components[].pins[].net 上。
  2. Nets 分组 JSON          —— Protel2/自定义：{nets:[{name,pins:[{designator,pinNumber}]}]}
  3. .eprj3 离线工程目录     —— 逐行 JSON（JSONL），解析 COMPONENT / WIRE / NET / PIN 行。

解析器只做归一化，不做任何"预设结果"填充；数据缺失就如实报告。
"""
from __future__ import annotations

import json
import os
from typing import Any, Dict, Iterable, List, Optional

from .model import Component, Net, Netlist, PinRef


def _get(m: Dict[str, Any], *keys: str, default: Any = "") -> Any:
    for k in keys:
        if isinstance(m, dict) and k in m and m[k] is not None:
            return m[k]
    return default


def _norm(s: Any) -> str:
    return str(s or "").strip()


# ---------- 来源 1：JLCEDA 网表 JSON ----------
def parse_jlceda_netlist(data: Dict[str, Any], source: str = "cli:JLCEDA") -> Netlist:
    """解析 lceda-pro getNetlist('JLCEDA') 返回的 JSON。

    JLCEDA 网表没有顶层 nets，连接关系在 components[].pins[].net。
    引脚上的网络字段可能是 net / netName / network。
    """
    nl = Netlist(source=source)
    net_map: Dict[str, List[PinRef]] = {}

    raw_comps = _get(data, "components", "Components", default=[]) or {}

    # 真实 JLCEDA 网表（lceda-pro getNetlist('JLCEDA') v4.1）结构：
    #   components: { "<uniqueId>": { props:{Designator,Value,Device,Footprint,...},
    #                                  pinInfoMap:{ "<pinId>": {number,net,name,...} } }, ... }
    # 早期/导出版本可能是数组：[{ designator, properties, pins:[{pinNumber,net}] }]
    # 两种都要支持，否则真实 CLI 数据会被解析成 0 —— 那"实质接入"就是假的。
    if isinstance(raw_comps, dict):
        entries = []
        for unique_id, comp in raw_comps.items():
            if not isinstance(comp, dict):
                continue
            props = comp.get("props", {}) or {}
            if not isinstance(props, dict):
                props = {}
            pim = comp.get("pinInfoMap", {}) or {}
            pins = []
            if isinstance(pim, dict):
                for pin_id, pin in pim.items():
                    if not isinstance(pin, dict):
                        continue
                    pins.append({
                        "pinNumber": _get(pin, "number", "pinNumber", "name"),
                        "net": _get(pin, "net", "netName"),
                        "primitiveId": pin_id,
                    })
            entries.append({
                "designator": _get(props, "Designator", "designator"),
                "value": _get(props, "Value", "value"),
                "device": _get(props, "Device", "DeviceName"),
                "footprint": _get(props, "Footprint", "FootprintName"),
                "pins": pins,
                "uniqueId": unique_id,
            })
    else:
        entries = [c for c in raw_comps if isinstance(c, dict)]

    for comp in entries:
        des = _norm(_get(comp, "designator", "ref", "Ref", "reference"))
        props = _get(comp, "properties", default={}) or {}
        if not isinstance(props, dict):
            props = {}
        value = _norm(_get(comp, "value", default=props.get("Value", "")))
        device = _norm(_get(comp, "device", "part", default=props.get("Device", "")))
        footprint = _norm(_get(comp, "footprint", default=props.get("Footprint", "")))
        pins_raw = _get(comp, "pins", "Pins", default=[]) or []

        pin_numbers: List[str] = []
        for pin in pins_raw:
            if not isinstance(pin, dict):
                continue
            pin_no = _norm(_get(pin, "pinNumber", "PinNumber", "number", "pin"))
            if pin_no:
                pin_numbers.append(pin_no)
            net_name = _get(pin, "net", "netName", "Net", "network")
            net_name = _norm(net_name)
            if not net_name or net_name.upper() in ("NC", "N/C", "NO_CONNECT"):
                continue
            net_map.setdefault(net_name, []).append(
                PinRef(designator=des, pin_number=pin_no,
                       primitive_id=_norm(_get(pin, "primitiveId")))
            )

        if des:
            nl.components.append(Component(
                designator=des, value=value, device=device,
                footprint=footprint, pins=pin_numbers,
            ))

    for name, pins in net_map.items():
        nl.nets.append(Net(name=name, pins=pins))
    return nl


# ---------- 来源 2：nets 分组 JSON ----------
def parse_nets_json(data: Dict[str, Any], source: str = "json:nets") -> Netlist:
    """解析 {nets:[{name,pins:[...]}], components:[...]} 结构。"""
    nl = Netlist(source=source)
    for c in _get(data, "components", default=[]) or []:
        if not isinstance(c, dict):
            continue
        nl.components.append(Component(
            designator=_norm(_get(c, "designator", "ref")),
            value=_norm(_get(c, "value")),
            device=_norm(_get(c, "device")),
            footprint=_norm(_get(c, "footprint")),
            pins=[_norm(x) for x in (_get(c, "pins", default=[]) or [])],
        ))
    for n in _get(data, "nets", default=[]) or []:
        if not isinstance(n, dict):
            continue
        pins: List[PinRef] = []
        for p in _get(n, "pins", default=[]) or []:
            if not isinstance(p, dict):
                continue
            pins.append(PinRef(
                designator=_norm(_get(p, "designator", "ref")),
                pin_number=_norm(_get(p, "pinNumber", "pin", "number")),
                primitive_id=_norm(_get(p, "primitiveId")),
            ))
        nl.nets.append(Net(
            name=_norm(_get(n, "name", "net")),
            pins=pins,
            net_flags=[_norm(x) for x in (_get(n, "netFlags", default=[]) or [])],
        ))
    return nl


# ---------- 来源 3：.eprj3 离线目录 ----------
def _iter_json_lines(path: str) -> Iterable[Dict[str, Any]]:
    """遍历 .eprj3 目录下所有 .json / .data 文件中的 JSON 行。"""
    for root, _dirs, files in os.walk(path):
        for fn in files:
            if not (fn.endswith(".json") or fn.endswith(".data") or fn.endswith(".jsonl")):
                continue
            fp = os.path.join(root, fn)
            try:
                with open(fp, "r", encoding="utf-8", errors="replace") as fh:
                    for line in fh:
                        line = line.strip()
                        if not line:
                            continue
                        try:
                            obj = json.loads(line)
                        except json.JSONDecodeError:
                            continue
                        if isinstance(obj, dict):
                            yield obj
            except OSError:
                continue


def parse_eprj3(path: str) -> Netlist:
    """解析 .eprj3 工程目录为 Netlist IR。

    eprj3 本地格式为逐行 JSON（见 lceda-pro doc format）。不同版本字段命名略有差异，
    这里做宽容匹配：COMPONENT 行取位号/属性，NET/WIRE/PIN 行取网络与引脚归属。
    解析不到的部分保持为空，由规则层报 warn，绝不臆造数据。
    """
    # 注意：反斜杠不能直接出现在 f-string 的 {} 表达式内（Python ≤3.11 会 SyntaxError），
    # 先算好 basename 再插值，保证 README 声明的 Python 3.9+ 成立。
    clean_path = path.rstrip("/\\")
    nl = Netlist(source=f"eprj3:{os.path.basename(clean_path)}")
    net_pins: Dict[str, List[PinRef]] = {}
    comp_pins: Dict[str, List[str]] = {}

    for obj in _iter_json_lines(path):
        typ = _norm(obj.get("type", obj.get("t", ""))).upper()
        payload = obj.get("data", obj.get("payload", obj))
        if not isinstance(payload, dict):
            continue

        # 器件行
        if "COMPONENT" in typ:
            des = _norm(_get(payload, "designator", "ref", "name"))
            props = payload.get("properties", {})
            if not isinstance(props, dict):
                props = {}
            value = _norm(_get(payload, "value", default=props.get("Value", "")))
            device = _norm(_get(payload, "device", default=props.get("Device", "")))
            if des:
                nl.components.append(Component(
                    designator=des, value=value, device=device,
                    pins=comp_pins.get(des, []),
                ))
            continue

        # 网络行：name + 连接引脚
        if typ in ("NET", "X_NET", "NETGROUP") or ("netName" in payload and "pins" in payload):
            net_name = _norm(_get(payload, "name", "netName", "net"))
            if not net_name:
                continue
            for p in _get(payload, "pins", default=[]) or []:
                if isinstance(p, dict):
                    des = _norm(_get(p, "designator", "ref"))
                    pno = _norm(_get(p, "pinNumber", "pin", "number"))
                else:
                    ref = _norm(p).split(".")
                    des, pno = ref[0], (ref[1] if len(ref) > 1 else "")
                if not des:
                    continue
                net_pins.setdefault(net_name, []).append(PinRef(des, pno))
                if des:
                    comp_pins.setdefault(des, []).append(pno)

    for name, pins in net_pins.items():
        nl.nets.append(Net(name=name, pins=pins))
    # 回填器件引脚
    for comp in nl.components:
        if not comp.pins:
            comp.pins = comp_pins.get(comp.designator, [])
    return nl


# ---------- 统一入口 ----------
def load_netlist(path_or_dict: Any, kind: str = "auto") -> Netlist:
    """自动识别输入并返回 Netlist IR。

    kind: auto | jlceda | nets | eprj3
    """
    if isinstance(path_or_dict, dict):
        if kind in ("auto", "nets") and "nets" in path_or_dict:
            return parse_nets_json(path_or_dict)
        return parse_jlceda_netlist(path_or_dict)

    path = str(path_or_dict)
    if os.path.isdir(path):
        return parse_eprj3(path)
    with open(path, "r", encoding="utf-8") as fh:
        data = json.load(fh)
    if not isinstance(data, dict):
        raise ValueError(f"网表文件顶层必须是 JSON 对象: {path}")
    if kind == "jlceda" or (kind == "auto" and "components" in data and "nets" not in data):
        return parse_jlceda_netlist(data, source=f"file:{os.path.basename(path)}")
    return parse_nets_json(data, source=f"file:{os.path.basename(path)}")
