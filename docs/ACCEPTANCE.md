# 目标验收表

> 赛事要求：README 须包含"目标验收表"。本表列出每条可验证目标、验证命令与实际结果。

| # | 目标 | 验收方法 | 期望结果 | 状态 |
| --- | --- | --- | --- | --- |
| A1 | 真实接入嘉立创 EDA CLI | `python -m lceda_nilm doctor` | `connected:true`，返回 bridgeVersion | ✅ 已验证 |
| A2 | 调用原生网表 API | `python scripts/export_real_netlist.py`（内部 invoke `eda.sch_Netlist.getNetlist('JLCEDA')`） | 产出真实 JLCEDA 网表（9 器件 / 6 网络 / 18 引脚）；须先 openDocument 激活 P1 否则返回空 | ✅ 已实测 |
| A3 | 解析真实 CLI 网表 | `python -m lceda_nilm check demo/real_netlist.json --contract examples/nilm-contract.json` | 解析器读出 6 网络 / 9 器件 / 18 引脚，R1–R7 全绿、退出码 0 | ✅ 已实测（修复了 dict+pinInfoMap 兼容性 bug） |
| A3b | 解析 .eprj3 离线工程 | `python -m lceda_nilm check <eprj3目录>` | 读出行数据并归一化 | ✅ 解析器就绪 |
| A4 | 合规工程通过 | `check tests/fixtures/good.json --contract tests/fixtures/contract.json` | 退出码 0，7/7 规则通过 | ✅ 已验证 |
| A5 | 互感器隔离违规被拦截 | `check tests/fixtures/bad_isolation.json` | 退出码 1，含 R1 违规 | ✅ 已验证 |
| A6 | 多重违规被精确定位 | `check tests/fixtures/bad_multiple.json` | 退出码 1，含 R2/R3/R4 违规+修复建议 | ✅ 已验证 |
| A7 | 确定性可复现 | `python -m unittest ... TestDeterminism` | 20 次报告 SHA-256 一致 | ✅ 已验证 |
| A8 | 三类报告输出 | `--format json/md/html` | 三种格式均正常生成 | ✅ 已验证 |
| A9 | 单元测试全覆盖 | `python -m unittest discover -s tests -v` | 74 tests OK（含跨模型/取证/语法兼容/身份解耦/在线验证器/一键演示/fail-closed/注入防护/电气层测试） | ✅ 已验证 |
| A10 | Agent 闭环接入 | SKILL.md 定义退出码自修复流程 + lceda-pro --mcp stdio | 任意模型 Agent 可消费退出码 | ✅ 已就绪 |
| A11 | 连续开发记录 | `docs/DEVLOG.md` + Git log | 从启动阶段逐条记录 | ✅ 进行中 |
| A12 | 演示视频 | `demo/demo.mp4` + `docs/DEMO_SCRIPT.md` | 110 秒 / 1280×720 / 6 场景完整覆盖，画面干净无弹窗 | ✅ 已录制 |
| A13 | 原理图 PDF 交付 | `demo/NILM_schematic_P1.pdf` | %PDF-1.4 / 1 页 / ~89KB，C2 修复后重新导出，可直接转发 | ✅ 已导出 |
| A14 | 实质接入真实性 | `tests/fixtures/real_netlist.json` + TestRealJLCEDAFormat | 真实 CLI 网表被解析并跑出规则结论，非预设结果 | ✅ 已验证 |
| A15 | 电容短接规则 R7 | `python -m unittest ... TestCapacitorShort` + `check real_netlist.json` | 构造两端同网电容被拦截；真实工程 C2 曾被抓出，修复后 R1–R7 全绿、退出码 0 | ✅ 已验证 |
| A16 | 网表导出可复现 | `python scripts/export_real_netlist.py --write` | openDocument→getNetlist→写 fixture 闭环，连续两次结果一致 | ✅ 已就绪 |
| A17 | 多模型兼容加分 | `python scripts/run_cross_model.py` | 10 家厂商 × 7 离线维全 PASS，退出码序列一致 `[1,0]`，矩阵+证据落盘 | ✅ 已实测 |
| A18 | 在线调用诚实性 | `python -m model_adapter live deepseek`（无 Key） | 返回 SKIP、不发网络请求、不伪造结果 | ✅ 已验证 |
| A19 | DeepSeek 会话接力取证 | `demo/deepseek_run_evidence.json` + 矩阵 D8=RUN-PROVED | 模型 `deepseek-v4.1-flash`、会话 `6171f261…`、退出码 [1,0]、model_id_matched=true | ✅ 已实测 |
| A20 | 通义会话取证升级 RUN-PROVED | `demo/qwen_run_evidence.json` + 矩阵 D8=RUN-PROVED | 第二次会话检出 `custom-local:qwen4-max`、`model_id_matched=true`、退出码 [1,0]、`project=qwen-run`；首次无标识的 RUN-CLAIMED 证据与声明文件保留为历史，不覆盖原始事实 | ✅ 已实测 |
| A21 | 五家模型同一任务真实运行 | `demo/deepseek_run_evidence.json` + `demo/qwen_run_evidence.json` + `demo/glm_run_evidence.json` + `demo/kimi_run_evidence.json` + `demo/hunyuan_run_evidence.json` + `docs/COMPAT_MATRIX.md` | DeepSeek/Qwen/GLM/Kimi/混元均由会话环境自动检出身份、闭环 `[1,0]`、违规项一致；矩阵摘要 `run_proved=[deepseek,qwen,kimi,glm,hunyuan]`、`run_claimed=[]`；通义另有"自主读契约→手动跑违规/合规检查→按 fix_hint 分析"的对话记录 | ✅ 已实测 |
| A22 | 厂商 key 与会话模型代号解耦 | `scripts/prove_model_run.py --identity-key` + `tests/test_model_adapter.py` 两条新测试 | 混元厂商 key=hunyuan、会话标识=hy4flash，证据如实记录环境原值并正确匹配 `model_id_matched=true`；矩阵识别为 RUN-PROVED，无伪造身份 | ✅ 已实测 |
| A23 | Fail-closed：空网表不得判 PASS | `python -m unittest tests.test_failclosed` | 空网表 → 退出码 3 `INPUT_ERROR`，不误判 0 | ✅ 已验证 |
| A24 | Fail-closed：契约对象不存在不得判 PASS | `python -m unittest tests.test_failclosed` | 契约 CT/ADC 网络或采样电阻缺失 → 退出码 2 `CONTRACT_ERROR`，CLI 也透传 2 | ✅ 已验证 |
| A25 | 报告注入防护 | `python -m unittest tests.test_failclosed.TestReportEscaping` | HTML/Markdown 中的 `<script>` / `<img onerror>` / `\|` 均被转义，不破坏报告、不注入脚本 | ✅ 已验证 |
| A26 | 契约电源/地网络缺失可见 | `python -m unittest tests.test_failclosed` | 缺失只产生 `W_CONTRACT_NET_ABSENT` 非致命提示（报告中可见），退出码与 `[1,0]` 闭环不变 | ✅ 已验证 |

| A27 | 电气参数实测（零配置） | `python -m lceda_nilm electrical tests/fixtures/good.json` | 从真实元件值算出 fc=33.86kHz、采样电阻 0.1Ω、CT 变比 1000:1、去耦 100nF；无 electrical 配置时只实测不判定、退出 0 | ✅ 已验证 |
| A28 | 电气规则 E1–E4 | `python -m unittest tests.test_electrical` | 1pF 占位去耦被 E3 抓出、fc 越界被 E1 抓出、功耗/压降被 E2 抓出、CT burden 超量程被 E4 抓出；均给 fix_hint 且退出 1 | ✅ 已验证 |
| A29 | 契约自动抽取 | `python -m lceda_nilm init --from-netlist tests/fixtures/good.json` | 从已验证网表推断 CT 网/ADC 网/采样电阻/电源地/引脚白名单；修复了误把 MCU(U1) 当采样电阻的 bug；抽取契约跑回原板仍退出 0 | ✅ 已验证 |
| A30 | 电气层不破坏既有闭环 | `python -m model_adapter replay` + `python scripts/quick_demo.py` | 零配置下电气层不改变退出码，10 家厂商仍 `[1,0]`、quick_demo 仍 `1→0` | ✅ 已验证 |

## 环境实测记录（2026-12-08）

```
Node v22.23.4 / npm 10.9.9
Python 3.13.14 / Git 2.55.0.windows.3
lceda-pro JLCEDA Pro 4.1.105.0339a6cd
doctor: endpoint=JLCEDAProcd53961b connected=true versionMatch=true
可用 API: DMT_Project.createProject / SCH_Netlist.getNetlist / SCH_Drc.check /
         SCH_SourcePrimitiveComponent.add / SCH_SourcePrimitiveWire.add /
         SCH_SourcePrimitiveAttribute.addNetLabel / SCH_Document.save /
         SCH_ManufactureData.getPngFile / getSvgFile / SYS_FileManager.getDocumentSource

登录账号后实测：createProject / openProject / createBoard / createSchematic /
createSchematicPage / lib_Device.search / Component.add 全部成功。
真实网表结构：components 为 dict，引脚在 pinInfoMap[].net；解析器已兼容并加测试锁定。
```

## 遗留项

- 评分权重官方尚未公布，作品按"功能/技术/应用/社区"四维度最大化覆盖。
- 演示视频为自动化驾驶舱录屏（`demo/cockpit.html` + `scripts/record_demo.py` + `scripts/recorder.py`），
  内容基于真实 CLI 运行结果；如需真人出镜解说，可另行补录。
- 真实工程已按 fix_hint 修正到**全绿**：R4 用 `examples/nilm-contract.json`（ESP32-S3 真实 41 脚白名单）
  替换过窄的测试契约；R5 通过移动 C3 到空旷坐标并补 3V3/GND 网络标签，形成真实对地去耦；
  R7 抓出 C2 两端都接 3V3 的隐蔽短路，将 C2 移到 (620,60) 并补 3V3/GND 标签修复。
  最终 **7/7 规则通过、退出码 0**，由 `TestRealProjectGreen` + `test_r7_clean_on_real_netlist` 双重锁定。
- 网表/DRC 等接口仅对"已打开并激活"的文档有效：直接 invoke `getNetlist` 会返回空字符串，
  必须先 `eda.dmt_EditorControl.openDocument(P1_UUID)`；`scripts/export_real_netlist.py` 已封装此前置步骤。
