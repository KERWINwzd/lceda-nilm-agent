"""模型无关 IR：工具规格、调用、结果、退出码语义、System Prompt。

这是整个适配层的"单一事实来源"。任何模型看到的工具定义、退出码含义、
以及 Agent 闭环规则都从这里生成，保证跨模型语义一致——只在线格式层做转换。
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


# ---- 工具规格（与模型无关的规范形式）----
TOOL_CHECK = "lceda_nilm_check"
TOOL_NETLIST = "lceda_nilm_netlist"
TOOL_RULES = "lceda_nilm_rules"

# JSON Schema：描述 check 工具的入参，与具体模型的 function-calling schema 对齐
CHECK_PARAMETERS: Dict[str, Any] = {
    "type": "object",
    "properties": {
        "netlist": {
            "type": "string",
            "description": "网表 JSON 文件路径，或 .eprj3 工程目录路径",
        },
        "contract": {
            "type": "string",
            "description": "硬件契约 JSON 路径（可选，缺省用内置契约）",
        },
        "format": {
            "type": "string",
            "enum": ["json", "md", "html"],
            "description": "报告格式，默认 json",
        },
        "project": {"type": "string", "description": "项目名，用于报告标题"},
    },
    "required": ["netlist"],
    "additionalProperties": False,
}

NETLIST_PARAMETERS: Dict[str, Any] = {
    "type": "object",
    "properties": {
        "project": {"type": "string", "description": "要打开的 .eprj3 工程路径（可选）"},
        "session": {"type": "string", "description": "EDA 会话 ID（可选）"},
        "out": {"type": "string", "description": "网表保存路径"},
    },
    "required": [],
    "additionalProperties": False,
}

RULES_PARAMETERS: Dict[str, Any] = {
    "type": "object",
    "properties": {},
    "required": [],
    "additionalProperties": False,
}


@dataclass(frozen=True)
class ToolSpec:
    """一个工具的中性定义。adapters 负责把它渲染成各家线格式。"""

    name: str
    description: str
    parameters: Dict[str, Any]


TOOLS: List[ToolSpec] = [
    ToolSpec(
        name=TOOL_CHECK,
        description=(
            "NILM 电流采集板硬件契约门禁。对嘉立创 EDA 网表/.eprj3 执行 7 条确定性领域规则"
            "（CT隔离、抗混叠RC、开尔文采样、引脚合法性、电源去耦、DNP暗桥、电容短接），"
            "返回结构化报告与退出码。退出码 0=全部通过；1=违反契约（按 violations[].fix_hint 修正后重跑）；"
            "2=契约矛盾（停下人工确认）；3=文件/环境异常。注意：本工具不调用大模型、不查预设答案，"
            "同样输入永远同样输出。"
        ),
        parameters=CHECK_PARAMETERS,
    ),
    ToolSpec(
        name=TOOL_NETLIST,
        description=(
            "从已打开的嘉立创 EDA 工程会话读取真实 JLCEDA 网表并保存为 JSON。"
            "需先 lceda-pro activate 并打开原理图；退出码 0=成功，3=环境异常。"
        ),
        parameters=NETLIST_PARAMETERS,
    ),
    ToolSpec(
        name=TOOL_RULES,
        description="列出内置领域规则清单。无参数，退出码恒为 0。",
        parameters=RULES_PARAMETERS,
    ),
]

EXIT_CODES: Dict[int, str] = {
    0: "PASS：全部通过，Agent 可汇报完成",
    1: "VIOLATION：违反硬件契约，按 violations[].fix_hint 修正工程后重跑，直到退出码为 0",
    2: "CONTRACT：契约与工程矛盾，停下并请求人工确认，不要猜测",
    3: "INPUT：文件/环境异常（路径不存在、CLI 未连接等），检查后重试",
}


@dataclass
class ToolCall:
    """归一化的工具调用（各家解析后统一到这个结构）。"""

    name: str
    arguments: Dict[str, Any] = field(default_factory=dict)
    call_id: str = ""
    raw: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {"name": self.name, "arguments": self.arguments, "call_id": self.call_id}


@dataclass
class ToolResult:
    """归一化的工具结果。exit_code 是 Agent 闭环的关键信号。"""

    call_id: str = ""
    exit_code: int = 3
    payload: Dict[str, Any] = field(default_factory=dict)
    text: str = ""

    @property
    def ok(self) -> bool:
        return self.exit_code == 0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "call_id": self.call_id,
            "exit_code": self.exit_code,
            "ok": self.ok,
            "payload": self.payload,
        }


SYSTEM_PROMPT_CORE = """你是硬件设计 Agent，使用嘉立创 EDA CLI 设计 NILM 电流互感器采样板。
你只能在拿到门禁工具退出码 0 后，才能向用户汇报"设计完成"。

## 强制流程
1. 用 netlist 工具从真实 EDA 会话读取网表（不得凭空编写网表内容）。
2. 用 check 工具对网表执行硬件契约门禁。
3. 读取退出码并按下面的语义动作；退出码非 0 时不得汇报完成。

## 退出码语义（跨模型完全一致）
- 0 PASS：全部通过，可以汇报完成。
- 1 VIOLATION：按报告的 violations[].fix_hint 逐条修正工程，然后重新调用 check，直到 0。
- 2 CONTRACT：契约与工程矛盾，停止并请求人工确认，不要猜测或绕过。
- 3 INPUT：文件/环境异常，检查路径与 lceda-pro 端点后重试。

## 边界
- 门禁工具是确定性规则引擎，不替代 ERC/DRC，也不做仿真；温升/噪声/保护速度需样机实测。
- 不要伪造网表、工具输出或退出码。若工具不可用，如实说明。

## 可用工具
{tool_table}
"""


def build_system_prompt(tool_table: Optional[str] = None) -> str:
    """生成模型无关 System Prompt。tool_table 由适配层按厂商格式注入工具清单。"""
    if tool_table is None:
        tool_table = "\n".join(f"- {t.name}: {t.description.splitlines()[0]}" for t in TOOLS)
    return SYSTEM_PROMPT_CORE.replace("{tool_table}", tool_table)


def tool_by_name(name: str) -> Optional[ToolSpec]:
    for t in TOOLS:
        if t.name == name:
            return t
    return None
