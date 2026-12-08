"""lceda-nilm-agent: NILM 采集板 AI 设计与领域自检工具。

面向嘉立创 EDA 专业版 CLI / .eprj3 工程数据，提供：
  1) 从真实网表（JLCEDA JSON）或 .eprj3 离线工程读取连接关系；
  2) 对 NILM 电流采集板执行确定性的领域规则检查；
  3) 输出结构化报告与稳定退出码，供 AI Agent 闭环自修复。

本包只依赖 Python 标准库，离线可复现。
"""

__version__ = "0.1.0"
