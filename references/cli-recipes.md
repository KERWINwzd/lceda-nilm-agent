# 嘉立创 EDA CLI 调用配方

> 来源：本机 `lceda-pro --help` 与 `lceda-pro doc api` 实测（2026-12-08，JLCEDA Pro 4.1.105）。

## 端点探测
```bash
lceda-pro activate          # 唤起/启动服务端
lceda-pro doctor            # 返回 endpoint / connected / bridgeVersion
```
输出为 JSON 信封（夹杂 Electron 日志行），解析时取以 `{` 开头且以 `}` 结尾的行。

## 会话管理
```bash
lceda-pro open --headless true              # 打开隐藏渲染会话，返回 sessionId
lceda-pro open --path <工程.eprj3>          # 打开指定工程（.eprj3 双向同步）
lceda-pro session list                       # 列出所有会话（含 origin: cli/user）
lceda-pro session close --session <id>
```

## invoke：在编辑器命令空间执行 JS（核心）
```bash
lceda-pro invoke --session <sid> \
  --code "return await eda.sch_Netlist.getNetlist('JLCEDA');" \
  --args '{}'
```
- `ok:true` 只表示代码跑起来，不代表业务成功——必须在 JS 内校验业务结果。
- 命令行长度上限约 32KB，大脚本用 `--code-file <path>`。
- Windows PowerShell 不捕获 stdout，必须用管道或本项目的 Python subprocess 包装。

## 常用 API（实测可用）

| 能力 | 调用 |
| --- | --- |
| 建工程 | `eda.dmt_Project.createProject(name, ...)`（需登录账号） |
| 建板子 | `eda.dmt_Board.createBoard()` |
| 建原理图 | `eda.dmt_Schematic.createSchematic(board)` |
| 建图页 | `eda.dmt_Schematic.createSchematicPage(sch)` |
| 放置器件 | `eda.sch_SourcePrimitiveComponent.add(...)` |
| 读网表 | `eda.sch_Netlist.getNetlist('JLCEDA')` → JSON，连接关系在 `components[].pins[].net` |
| DRC | `eda.sch_Drc.check(...)` |
| 导出文档源码 | `eda.sys_FileManager.getDocumentSource(uuid)` |

## MCP 接入
```bash
lceda-pro --mcp stdio                 # 本地 Agent（Claude Code / Cursor / WorkBuddy）
lceda-pro --mcp http --port 3030 --token <token>
```
本工具通过退出码与 Agent 对接，不依赖 MCP 也能工作；MCP 供需要标准协议的 Agent 选用。

## 本环境的注意事项
- 未登录账号时 `createProject` 内部读 `username` 失败 → 云端建工程不可用。
- 作品主路径走离线 `.eprj3` 解析 + 已打开工程的网表读取，不依赖登录，评委可复现。
