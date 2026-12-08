"""lceda-pro CLI 适配层：真实调用嘉立创 EDA 专业版命令行。

赛事硬要求"实质接入 CLI"——本模块是接入点，不做任何 mock：
  - doctor()          探测端点连通
  - get_netlist()     通过 invoke 调用 eda.sch_Netlist.getNetlist('JLCEDA')
  - export_eprj3()    通过 invoke 调用 eda.sys_FileManager.getDocumentSource 导出文档源码
  - run()             通用 invoke 包装

注意：Windows 上 PowerShell 不捕获 lceda-pro stdout，本模块统一用 subprocess 管道读取。
未登录账号时云端建工程 API 会失败，此时脚本会给出明确提示，不伪造结果。
"""
from __future__ import annotations

import json
import shutil
import subprocess
from typing import Any, Dict, List, Optional

from .model import Netlist


class CLIError(RuntimeError):
    pass


class LCedaPro:
    def __init__(self, exe: str = "lceda-pro", timeout: int = 120):
        self.exe = exe
        self.timeout = timeout
        self._session: Optional[str] = None

    # ---- 基础 ----
    def available(self) -> bool:
        return shutil.which(self.exe) is not None

    def _call(self, args: List[str]) -> Dict[str, Any]:
        if not self.available():
            raise CLIError(f"未找到 {self.exe}，请安装嘉立创 EDA 专业版并确认 CLI 在 PATH")
        cmd = [self.exe] + args
        try:
            proc = subprocess.run(
                cmd, capture_output=True, text=True, timeout=self.timeout, encoding="utf-8", errors="replace",
            )
        except subprocess.TimeoutExpired as e:
            raise CLIError(f"CLI 调用超时: {' '.join(args)}") from e
        return self._envelope(proc.stdout, proc.stderr, cmd)

    @staticmethod
    def _envelope(stdout: str, stderr: str, cmd: List[str]) -> Dict[str, Any]:
        """从混合 Electron 日志的输出里抽出 JSON 信封。"""
        for line in (stdout or "").splitlines():
            line = line.strip()
            if line.startswith("{") and line.endswith("}"):
                try:
                    return json.loads(line)
                except json.JSONDecodeError:
                    continue
        raise CLIError(f"CLI 未返回合法 JSON。cmd={cmd!r} stdout={stdout[:300]!r} stderr={stderr[:200]!r}")

    # ---- 端点 ----
    def doctor(self) -> Dict[str, Any]:
        env = self._call(["doctor"])
        if not env.get("ok"):
            raise CLIError(f"doctor 失败: {env.get('error')}")
        return env.get("value", {})

    def open_session(self, path: Optional[str] = None, headless: bool = True) -> str:
        args = ["open"]
        if path:
            args += ["--path", path]
        args += ["--headless", "true" if headless else "false"]
        env = self._call(args)
        if not env.get("ok"):
            raise CLIError(f"open 失败: {env.get('error')}")
        self._session = env["value"]["sessionId"]
        return self._session

    def activate(self) -> None:
        self._call(["activate"])

    def close_session(self, session: Optional[str] = None, destroy: bool = False) -> None:
        sid = session or self._session
        if not sid:
            return
        args = ["session", "close", "--session", sid]
        if destroy:
            args.append("--destroy")
        try:
            self._call(args)
        except CLIError:
            pass
        if sid == self._session:
            self._session = None

    # ---- invoke ----
    def invoke(self, code: str, session: Optional[str] = None,
               args: Optional[Dict[str, Any]] = None, timeout: Optional[int] = None) -> Any:
        sid = session or self._session
        if not sid:
            raise CLIError("invoke 需要 session，请先 open_session 或传入 --session")
        cmd_args = ["invoke", "--session", sid, "--code", code, "--args", json.dumps(args or {}, ensure_ascii=False)]
        if timeout:
            cmd_args += ["--timeout", str(timeout)]
        env = self._call(cmd_args)
        if not env.get("ok"):
            raise CLIError(f"invoke 执行失败: {env.get('error')}")
        return env.get("value")

    # ---- 领域操作 ----
    def get_netlist_json(self, session: Optional[str] = None) -> Dict[str, Any]:
        """真实调用 eda.sch_Netlist.getNetlist('JLCEDA')，返回原始 JSON 网表。"""
        code = (
            "const r = await eda.sch_Netlist.getNetlist('JLCEDA');"
            "if(typeof r === 'string'){ try{ return JSON.parse(r); }catch(e){ return {raw:r}; } }"
            "return r;"
        )
        value = self.invoke(code, session=session)
        if isinstance(value, dict) and value.get("error"):
            raise CLIError(f"getNetlist 业务失败: {value['error']}")
        if not isinstance(value, dict):
            raise CLIError(f"getNetlist 返回类型异常: {type(value).__name__}")
        return value

    def get_netlist(self, session: Optional[str] = None) -> Netlist:
        from .datasource import parse_jlceda_netlist
        raw = self.get_netlist_json(session=session)
        if "raw" in raw and "components" not in raw:
            raise CLIError("getNetlist 返回非 JSON 文本，请在打开了原理图的工程会话中调用")
        return parse_jlceda_netlist(raw, source="cli:JLCEDA")

    def export_document_source(self, doc_uuid: str, session: Optional[str] = None) -> str:
        """导出文档源码（.eprj3 行文本），用于离线存档/复现。"""
        code = (
            "const args=__CLI__.args;"
            "return await eda.sys_FileManager.getDocumentSource(args.uuid);"
        )
        return self.invoke(code, session=session, args={"uuid": doc_uuid})
