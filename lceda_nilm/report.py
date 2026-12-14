"""报告生成：JSON / Markdown / 单文件 HTML。确定性输出，可复现哈希。

安全：所有来自网表/契约的字符串（位号、网络名、fix_hint、项目名）在写入
HTML/Markdown 前一律转义，避免工程数据里的 `<script>` / `|` 破坏报告或注入脚本。
"""
from __future__ import annotations

import html
import json
from typing import Any, Dict, List

from .rules import CheckResult, Violation


def _h(value: Any) -> str:
    """HTML 转义：防止网表/契约内容注入（XSS）或破坏标签结构。"""
    return html.escape(str(value if value is not None else ""), quote=True)


def _md(value: Any) -> str:
    """Markdown 表格转义：竖线与换行会破坏表格，尖括号避免被当作原始 HTML。"""
    s = str(value if value is not None else "")
    return s.replace("|", "\\|").replace("\r", " ").replace("\n", " ").replace("<", "&lt;").replace(">", "&gt;")


def to_json(result: CheckResult, indent: int = 2) -> str:
    return json.dumps(result.to_dict(), ensure_ascii=False, indent=indent, sort_keys=False)


def _rows_md(violations: List[Violation]) -> List[str]:
    return [
        f"| {_md(v.rule_id)} | {_md(v.severity)} | {_md(v.message)} | {_md(v.fix_hint)} |"
        for v in violations
    ]


def to_markdown(result: CheckResult) -> str:
    d = result.to_dict()
    lines = [
        f"# 嘉立创 EDA 硬件契约检查报告 — {_md(d['project'])}",
        "",
        f"- 结论：**{_md(d['result'])}**",
        f"- 退出码：{d['exit_code']}",
        f"- 规则总数：{d['total']}，通过：{d['passed']}，违规：{d['violation_count']}",
        "",
    ]
    # 前置致命错误优先展示（契约矛盾 / 输入异常）
    if d.get("input_errors"):
        lines += ["## 输入异常（退出码 3）", "",
                  "| 规则 | 级别 | 说明 | 修复建议 |",
                  "| --- | --- | --- | --- |"] + _rows_md(result.input_errors) + [""]
    if d.get("contract_errors"):
        lines += ["## 契约矛盾（退出码 2）", "",
                  "| 规则 | 级别 | 说明 | 修复建议 |",
                  "| --- | --- | --- | --- |"] + _rows_md(result.contract_errors) + [""]
    if d.get("warnings"):
        lines += ["## 非致命提示（不影响退出码）", "",
                  "| 规则 | 级别 | 说明 | 修复建议 |",
                  "| --- | --- | --- | --- |"] + _rows_md(result.warnings) + [""]

    lines += ["| 规则 | 级别 | 说明 | 修复建议 |", "| --- | --- | --- | --- |"]
    if not d["violations"]:
        lines.append("| — | — | 全部通过 | — |")
    else:
        lines += _rows_md(result.violations)
    if d["skipped"]:
        lines += ["", f"> 跳过规则：{', '.join(_md(x) for x in d['skipped'])}"]
    if d.get("electrical_metrics"):
        lines += ["", "## 电气参数实测（真实元件值计算，非预设答案）", "",
                  "| 参数 | 实测值 | 单位 | 来源 / 说明 |",
                  "| --- | --- | --- | --- |"]
        for m in d["electrical_metrics"]:
            val = m.get("value")
            val_s = f"{val:.4g}" if isinstance(val, (int, float)) else _md(val)
            lines.append(f"| {_md(m.get('name'))} | {_md(val_s)} | {_md(m.get('unit'))} "
                         f"| {_md(m.get('detail'))} |")
    return "\n".join(lines) + "\n"


def _rows_html(violations: List[Violation]) -> str:
    rows = "".join(
        f"<tr><td>{_h(v.rule_id)}</td><td>{_h(v.severity)}</td>"
        f"<td>{_h(v.message)}</td><td>{_h(v.fix_hint)}</td></tr>"
        for v in violations
    )
    return rows or "<tr><td colspan='4'>无</td></tr>"


def to_html(result: CheckResult) -> str:
    """零依赖单文件 HTML，便于赛事演示视频展示；输出已转义，防止 XSS。"""
    d = result.to_dict()
    color = "#1a7f37" if d["result"] == "PASS" else "#c62828"

    fatal_section = ""
    if d.get("input_errors"):
        fatal_section += (
            "<h2>输入异常（退出码 3）</h2><table><thead><tr><th>规则</th><th>级别</th>"
            "<th>问题</th><th>修复建议</th></tr></thead><tbody>"
            + _rows_html(result.input_errors) + "</tbody></table>"
        )
    if d.get("contract_errors"):
        fatal_section += (
            "<h2>契约矛盾（退出码 2）</h2><table><thead><tr><th>规则</th><th>级别</th>"
            "<th>问题</th><th>修复建议</th></tr></thead><tbody>"
            + _rows_html(result.contract_errors) + "</tbody></table>"
        )
    if d.get("warnings"):
        fatal_section += (
            "<h2>非致命提示（不影响退出码）</h2><table><thead><tr><th>规则</th><th>级别</th>"
            "<th>问题</th><th>修复建议</th></tr></thead><tbody>"
            + _rows_html(result.warnings) + "</tbody></table>"
        )
    if fatal_section:
        fatal_section = "<section>" + fatal_section + "</section>"

    elec_section = ""
    if d.get("electrical_metrics"):
        rows = "".join(
            f"<tr><td>{_h(m.get('name'))}</td><td>{_h(m.get('value'))}</td>"
            f"<td>{_h(m.get('unit'))}</td><td>{_h(m.get('detail'))}</td></tr>"
            for m in d["electrical_metrics"]
        )
        elec_section = (
            "<h2>电气参数实测（真实元件值计算）</h2><table><thead><tr><th>参数</th>"
            "<th>实测值</th><th>单位</th><th>来源 / 说明</th></tr></thead><tbody>"
            + rows + "</tbody></table>"
        )

    return f"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<title>硬件契约检查报告</title><style>
body{{font-family:system-ui,-apple-system,"Microsoft YaHei",sans-serif;margin:2rem;color:#222}}
h1{{font-size:1.4rem}} h2{{font-size:1.1rem;margin-top:1.5rem}}
.badge{{display:inline-block;padding:.25rem .7rem;border-radius:1rem;
background:{color};color:#fff;font-weight:600}}
table{{border-collapse:collapse;width:100%;margin-top:1rem}}
th,td{{border:1px solid #ddd;padding:.5rem .7rem;text-align:left;font-size:.9rem}}
th{{background:#f5f5f5}}</style></head><body>
<h1>嘉立创 EDA 硬件契约检查 — {_h(d['project'])}</h1>
<p><span class="badge">{_h(d['result'])}</span> 退出码 {d['exit_code']} · 规则 {d['total']}
· 通过 {d['passed']} · 违规 {d['violation_count']}</p>
{fatal_section}
<table><thead><tr><th>规则</th><th>级别</th><th>问题</th><th>修复建议</th></tr></thead>
<tbody>{_rows_html(result.violations)}</tbody></table>
{elec_section}</body></html>"""
