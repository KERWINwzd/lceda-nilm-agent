# 演示视频脚本（约 3 分钟，无需露脸/专业剪辑）

> 赛事要求：展示使用场景、实际操作及运行结果。以下为分镜，录屏即可。

## 镜头 1 — 痛点引入（0:00-0:25）
- 画面：文字卡片"ERC/DRC 全绿 ≠ 上电安全"
- 旁白：AI 用嘉立创 EDA 画电流采集板，网表和 DRC 都过了，但互感器二次侧忘了 TVS、ADC 忘了抗混叠 RC、AI 还编了个不存在的 GPIO22——板子打回来就是废板。今天做一个给 AI 兜底的硬件契约门禁。

## 镜头 2 — 真实接入 CLI（0:25-0:55）
- 操作：终端运行
  ```
  python -m lceda_nilm doctor
  ```
- 画面：展示 `connected:true` 与 `bridgeVersion`
- 旁白：先确认嘉立创 EDA CLI 端点连通，这是真实接入，不是预设结果。

## 镜头 3 — 合规工程放行（0:55-1:30）
- 操作：
  ```
  python -m lceda_nilm check tests/fixtures/good.json --contract tests/fixtures/contract.json --format md
  echo $?    # 0
  ```
- 画面：报告 PASS，7/7 通过，退出码 0
- 旁白：一块设计正确的 CT 采集板，7 条规则全过，退出码 0，AI 可以放心交付。

## 镜头 4 — 违规工程拦截（1:30-2:20）
- 操作：
  ```
  python -m lceda_nilm check tests/fixtures/bad_multiple.json --contract tests/fixtures/contract.json --format md
  echo $?    # 1
  ```
- 画面：报告 VIOLATION，逐条高亮 R2/R3/R4 与 fix_hint
- 旁白：换成 AI 常犯错的工程，立刻定位三个问题：ADC 没抗混叠 RC、采样电阻没做开尔文、GPIO22 根本不存在。每条都给出修复建议，退出码 1，Agent 会按提示自动改到通过为止。

## 镜头 5 — 确定性与闭环（2:20-2:50）
- 操作：
  ```
  python -m unittest discover -s tests -v
  ```
- 画面：测试全部通过；展示 `docs/ACCEPTANCE.md` 验收表与跨模型兼容矩阵
- 旁白：测试覆盖 7 条领域规则、跨模型协议适配和 Python 版本兼容，20 次连跑报告哈希一致。Agent 读退出码就能形成"改图→自检→修复"闭环，这就是给硬件开发装的编译器。

## 镜头 6 — 收尾（2:50-3:00）
- 画面：仓库首页 + GitHub 链接
- 旁白：开源在 GitHub，欢迎拿你的板子试跑。
