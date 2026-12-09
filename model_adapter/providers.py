"""模型厂商注册表：报名填写的 10 家全球厂商 → 3 类工具调用协议族。

赛事评分："通过同一任务实测的厂商越多，兼容性加分越多。以提交作品时的验证记录为准。"
因此这里显式登记 10 家厂商与各自的工具调用线格式族；适配层只需实现 3 类协议，
即可覆盖全部 10 家。每家的 env_key / base_url / model 供"填 Key 后真实在线调用"使用。

不硬编码任何 API Key；未填 Key 时 live 模式返回 SKIP，绝不伪造调用结果。
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional

PROTO_OPENAI = "openai"       # OpenAI function calling（事实标准，多数厂商兼容）
PROTO_ANTHROPIC = "anthropic"  # Anthropic tool_use content blocks
PROTO_GEMINI = "gemini"        # Google functionDeclarations

PROTOCOLS: Dict[str, str] = {
    PROTO_OPENAI: "OpenAI function calling 风格（tools=[{type:function,function:{...}}]）",
    PROTO_ANTHROPIC: "Anthropic tool_use（content blocks type=tool_use）",
    PROTO_GEMINI: "Google functionDeclarations（tools=[{function_declarations:[...]}]）",
}


@dataclass(frozen=True)
class Provider:
    key: str                 # 内部标识
    name: str                # 展示名（中文/英文）
    vendor: str              # 厂商
    protocol: str            # 协议族
    env_key: str             # API Key 环境变量名
    base_url: str            # OpenAI 兼容端点（live 模式用）
    model: str               # 默认模型 id（live 模式用）
    region: str = "全球"
    note: str = ""


PROVIDERS: List[Provider] = [
    # ---- OpenAI function calling 兼容族（7 家）----
    Provider("deepseek", "DeepSeek", "深度求索", PROTO_OPENAI,
             "DEEPSEEK_API_KEY", "https://api.deepseek.com/v1", "deepseek-chat",
             note="OpenAI 兼容接口"),
    Provider("openai", "OpenAI GPT", "OpenAI", PROTO_OPENAI,
             "OPENAI_API_KEY", "https://api.openai.com/v1", "gpt-4o-mini",
             note="function calling 规范源头"),
    Provider("qwen", "通义千问 Qwen", "阿里云", PROTO_OPENAI,
             "DASHSCOPE_API_KEY", "https://dashscope.aliyuncs.com/compatible-mode/v1",
             "qwen-plus", note="DashScope OpenAI 兼容模式"),
    Provider("doubao", "豆包 Doubao", "字节跳动", PROTO_OPENAI,
             "ARK_API_KEY", "https://ark.cn-beijing.volces.com/api/v3",
             "doubao-seed-1-6", note="火山方舟 OpenAI 兼容接口"),
    Provider("kimi", "Kimi", "月之暗面", PROTO_OPENAI,
             "MOONSHOT_API_KEY", "https://api.moonshot.cn/v1", "moonshot-v1-8k",
             note="OpenAI 兼容接口"),
    Provider("glm", "智谱 GLM", "智谱 AI", PROTO_OPENAI,
             "ZHIPU_API_KEY", "https://open.bigmodel.cn/api/paas/v4", "glm-4-flash",
             note="OpenAI 兼容接口"),
    Provider("hunyuan", "混元 Hunyuan", "腾讯", PROTO_OPENAI,
             "HUNYUAN_API_KEY", "https://api.hunyuan.cloud.tencent.com/v1", "hunyuan-turbo",
             note="OpenAI 兼容接口"),
    # ---- Anthropic tool_use 族（1 家）----
    Provider("claude", "Claude", "Anthropic", PROTO_ANTHROPIC,
             "ANTHROPIC_API_KEY", "https://api.anthropic.com/v1", "claude-3-5-haiku-latest",
             note="tool_use content block，非 OpenAI 格式"),
    # ---- Google functionDeclarations 族（1 家）----
    Provider("gemini", "Gemini", "Google", PROTO_GEMINI,
             "GEMINI_API_KEY", "https://generativelanguage.googleapis.com/v1beta",
             "gemini-2.0-flash", note="functionDeclarations，非 OpenAI 格式"),
    # ---- 百度文心：OpenAI 兼容（ERNIE 4.X 兼容模式）----
    Provider("ernie", "文心一言 ERNIE", "百度", PROTO_OPENAI,
             "ERNIE_API_KEY", "https://qianfan.baidubce.com/v2", "ernie-4.0-8k",
             note="千帆 OpenAI 兼容模式"),
]


def get_provider(key: str) -> Optional[Provider]:
    for p in PROVIDERS:
        if p.key == key or p.name.lower() == key.lower():
            return p
    return None


def by_protocol() -> Dict[str, List[Provider]]:
    out: Dict[str, List[Provider]] = {}
    for p in PROVIDERS:
        out.setdefault(p.protocol, []).append(p)
    return out
