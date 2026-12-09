"""跨模型适配层：让任意大模型 Agent 都能一致地消费 lceda-nilm-guard 门禁工具。

设计要点（对齐赛事"多模型兼容加分"）：
  - 契约层是**模型无关 IR**：工具定义、退出码语义、fix_hint 闭环对所有模型一致；
  - 协议族仅 3 类（openai / anthropic / gemini），覆盖报名填写的 10 家全球厂商；
  - 本层只做"格式适配 + 退出码消费"，不伪造任何 LLM 在线调用；
  - 离线回放引擎用各厂商线格式录制轨迹，真实调用本地规则引擎验证闭环。

子模块：
  contract.py   统一 IR（工具规格 / 调用 / 结果 / 退出码）
  providers.py  10 家厂商注册表 + 3 类协议族
  adapters.py   三类协议的渲染与解析
  replay.py     离线回放：真实执行工具 + 消费退出码
  audit.py      兼容性审计 → 矩阵
  live.py       可选：填 API Key 后的真实在线调用（标准库 urllib，零依赖）
"""
from __future__ import annotations

__version__ = "0.1.0"

from .contract import (  # noqa: F401
    TOOLS,
    EXIT_CODES,
    ToolCall,
    ToolResult,
    build_system_prompt,
)
from .providers import PROVIDERS, PROTOCOLS, get_provider  # noqa: F401
