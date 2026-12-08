"""领域数据模型：把网表 / .eprj3 归一化为统一 IR（中间表示）。

权威字段来源：lceda-pro `doc api --class-name ISCH_SourceNetlistNet`：
    ISCH_SourceNetlistNet   { name, pins[], netFlags[] }
    ISCH_SourceNetlistNetPin{ primitiveId, designator, pinNumber }
因此网表 IR 以 net -> pins(designator,pinNumber) 为骨架，规则和数据源都只依赖它。
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Optional, Set, Tuple


@dataclass(frozen=True)
class PinRef:
    """一个网络上的连接引脚。designator 为位号，pin_number 为引脚号。"""

    designator: str
    pin_number: str
    primitive_id: str = ""

    @property
    def ref(self) -> str:
        return f"{self.designator}.{self.pin_number}"

    def __str__(self) -> str:
        return self.ref


@dataclass
class Net:
    """一条网络：名称 + 连接其上的引脚集合。"""

    name: str
    pins: List[PinRef] = field(default_factory=list)
    net_flags: List[str] = field(default_factory=list)

    def pin_refs(self) -> Set[str]:
        return {p.ref for p in self.pins}

    def designators(self) -> Set[str]:
        return {p.designator for p in self.pins}


@dataclass
class Component:
    """一个器件实例。value 通常是阻容值或器件型号。"""

    designator: str
    value: str = ""
    device: str = ""
    footprint: str = ""
    pins: List[str] = field(default_factory=list)  # 该器件占用的引脚号

    def has_pin(self, pin_number: str) -> bool:
        return pin_number in self.pins


@dataclass
class Netlist:
    """归一化网表 IR。"""

    nets: List[Net] = field(default_factory=list)
    components: List[Component] = field(default_factory=list)
    source: str = "unknown"

    # ---- 索引 ----
    def net_by_name(self, name: str) -> Optional[Net]:
        target = name.strip().upper()
        for n in self.nets:
            if n.name.strip().upper() == target:
                return n
        return None

    def component_by_ref(self, designator: str) -> Optional[Component]:
        target = designator.strip().upper()
        for c in self.components:
            if c.designator.strip().upper() == target:
                return c
        return None

    def all_net_names(self) -> Set[str]:
        return {n.name.strip().upper() for n in self.nets}

    # ---- 连接关系查询（规则引擎用）----
    def nets_of_pin(self, designator: str, pin_number: str) -> List[str]:
        """某个引脚接到了哪些网络。正常应为 0 或 1 条。"""
        ref = f"{designator.strip().upper()}.{pin_number.strip()}"
        return [n.name for n in self.nets if ref in n.pin_refs()]

    def nets_of_component(self, designator: str) -> List[str]:
        d = designator.strip().upper()
        return [n.name for n in self.nets if d in n.designators()]

    def components_on_net(self, net_name: str) -> List[Component]:
        net = self.net_by_name(net_name)
        if net is None:
            return []
        refs = net.designators()
        return [c for c in self.components if c.designator.strip().upper() in refs]

    def summary(self) -> Dict[str, int]:
        return {
            "nets": len(self.nets),
            "components": len(self.components),
            "pins": sum(len(n.pins) for n in self.nets),
        }
