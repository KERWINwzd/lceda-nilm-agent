# 目标验收表

> 赛事要求：README 须包含"目标验收表"。本表列出每条可验证目标、验证命令与实际结果。

| # | 目标 | 验收方法 | 期望结果 | 状态 |
| --- | --- | --- | --- | --- |
| A1 | 真实接入嘉立创 EDA CLI | `python -m lceda_nilm doctor` | `connected:true`，返回 bridgeVersion | ✅ 已验证 |
| A2 | 调用原生网表 API | `python -m lceda_nilm netlist --out netlist.json`（在已打开工程会话） | 产出 JLCEDA JSON 网表 | ✅ API 已接入（本环境未登录，离线路径兜底） |
| A3 | 解析 .eprj3 离线工程 | `python -m lceda_nilm check <eprj3目录>` | 读出行数据并归一化 | ✅ 解析器就绪 |
| A4 | 合规工程通过 | `check tests/fixtures/good.json --contract tests/fixtures/contract.json` | 退出码 0，6/6 规则通过 | ✅ 已验证 |
| A5 | 互感器隔离违规被拦截 | `check tests/fixtures/bad_isolation.json` | 退出码 1，含 R1 违规 | ✅ 已验证 |
| A6 | 多重违规被精确定位 | `check tests/fixtures/bad_multiple.json` | 退出码 1，含 R2/R3/R4 违规+修复建议 | ✅ 已验证 |
| A7 | 确定性可复现 | `python -m unittest ... TestDeterminism` | 20 次报告 SHA-256 一致 | ✅ 已验证 |
| A8 | 三类报告输出 | `--format json/md/html` | 三种格式均正常生成 | ✅ 已验证 |
| A9 | 单元测试全覆盖 | `python -m unittest discover -s tests -v` | 7 tests OK | ✅ 已验证 |
| A10 | Agent 闭环接入 | SKILL.md 定义退出码自修复流程 + lceda-pro --mcp stdio | 任意模型 Agent 可消费退出码 | ✅ 已就绪 |
| A11 | 连续开发记录 | `docs/DEVLOG.md` + Git log | 从启动阶段逐条记录 | ✅ 进行中 |
| A12 | 演示视频 | `demo/demo.mp4` + `docs/DEMO_SCRIPT.md` | 110 秒 / 1280×720 / 6 场景完整覆盖，画面干净无弹窗 | ✅ 已录制 |

## 环境实测记录（2026-12-08）

```
Node v22.23.4 / npm 10.9.9
Python 3.13.14 / Git 2.55.0.windows.3
lceda-pro JLCEDA Pro 4.1.105.0339a6cd
doctor: endpoint=JLCEDAProcd53961b connected=true versionMatch=true
可用 API: DMT_Project.createProject / SCH_Netlist.getNetlist / SCH_Drc.check /
         SCH_SourcePrimitiveComponent.add / SYS_FileManager.getDocumentSource
```

## 遗留项

- 评分权重官方尚未公布，作品按"功能/技术/应用/社区"四维度最大化覆盖。
- 演示视频为自动化驾驶舱录屏（`demo/cockpit.html` + `scripts/record_demo.py` + `scripts/recorder.py`），
  内容基于真实 CLI 运行结果；如需真人出镜解说，可另行补录。
- 云端 `createProject` 需登录 EDA 账号；已实测登录后可成功建工程/板子/原理图/图页/放置元件（见 DEVLOG）。
