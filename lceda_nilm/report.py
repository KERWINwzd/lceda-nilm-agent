"""报告生成：JSON / Markdown / 单文件 HTML。确定性输出，可复现哈希。"""
from __future__ import annotations

import json
from typing import Any, Dict

from .rules import CheckResult


def to_json(result: CheckResult, indent: int = 2) -> str:
    return json.dumps(result.to_dict(), ensure_ascii=False, indent=indent, sort_keys=False)


def to_markdown(result: CheckResult) -> str:
    d = result.to_dict()
    lines = [
        f"# 嘉立创 EDA 硬件契约检查报告 — {d['project']}",
        "",
        f"- 结论：**{d['result']}**",
        f"- 规则总数：{d['total']}，通过：{d['passed']}，违规：{d['violation_count']}",
        "",
        "| 规则 | 级别 | 说明 | 修复建议 |",
        "| --- | --- | --- | --- |",
    ]
    if not d["violations"]:
        lines.append("| — | — | 全部通过 | — |")
    for v in d["violations"]:
        lines.append(
            f"| {v['rule_id']} | {v['severity']} | {v['message']} | {v['fix_hint']} |"
        )
    if d["skipped"]:
        lines += ["", f"> 跳过规则：{', '.join(d['skipped'])}"]
    return "\n".join(lines) + "\n"


def to_html(result: CheckResult) -> str:
    """零依赖单文件 HTML，便于赛事演示视频展示。"""
    d = result.to_dict()
    rows = "".join(
        f"<tr><td>{v['rule_id']}</td><td>{v['severity']}</td><td>{v['message']}</td>"
        f"<td>{v['fix_hint']}</td></tr>"
        for v in d["violations"]
    ) or "<tr><td colspan='4'>全部通过</td></tr>"
    color = "#1a7f37" if d["result"] == "PASS" else "#c62828"
    return f"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<title>硬件契约检查报告</title><style>
body{{font-family:system-ui,-apple-system,"Microsoft YaHei",sans-serif;margin:2rem;color:#222}}
h1{{font-size:1.4rem}} .badge{{display:inline-block;padding:.25rem .7rem;border-radius:1rem;
background:{color};color:#fff;font-weight:600}} table{{border-collapse:collapse;width:100%;margin-top:1rem}}
th,td{{border:1px solid #ddd;padding:.5rem .7rem;text-align:left;font-size:.9rem}}
th{{background:#f5f5f5}}</style></head><body>
<h1>嘉立创 EDA 硬件契约检查 — {d['project']}</h1>
<p><span class="badge">{d['result']}</span> 规则 {d['total']} · 通过 {d['passed']} · 违规 {d['violation_count']}</p>
<table><thead><tr><th>规则</th><th>级别</th><th>问题</th><th>修复建议</th></tr></thead>
<tbody>{rows}</tbody></table></body></html>"""
