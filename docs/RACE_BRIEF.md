# 冲奖一页纸（答辩 / 自评 / 评委速览）

> 一页讲清：解决什么问题、凭什么原创、证据在哪、边界在哪。60 秒路演稿在文末。

## 一、一句话定位

**给 AI 画硬件装一个"编译器"**：AI 用嘉立创 EDA 改完 NILM 电流采集板后，本工具在交付前做确定性门禁，拦住 ERC/DRC 全绿也漏掉、但上电就废板的领域陷阱。

## 二、真实痛点（不是假设）

电流互感器采集板有 7 类"电气规则正确、物理上翻车"的坑：

| 场景 | ERC/DRC 会报吗 | 后果 |
| --- | --- | --- |
| CT 二次侧无 TVS/限流 | 不报 | 浪涌打穿 ADC |
| ADC 无抗混叠 RC | 不报 | 谐波特征被噪声污染，NILM 识别失效 |
| 采样电阻非开尔文 | 不报 | 功率地压降串入采样，电流读数偏移 |
| AI 编造不存在的引脚 | 不报（netlist 里自洽） | 固件与硬件对不上，板子点不亮 |
| 电源脚无去耦 | 不报 | 高频噪声导致 ADC 跳动 |
| 调试 0Ω 未删（DNP 暗桥） | 不报 | 总线被意外短接 |
| 电容两端同网络 | 不报 | 电容等于没接（**真实工程 C2 就被抓出过**） |

这些不是编的：R7 在真实网表里抓出 C2 两端都接 3V3，按 fix_hint 修复后 R1–R7 全绿。

## 三、创新点（凭什么拿技术分）

1. **模型无关确定性门禁**：工具内核不调用大模型、不查预设答案——同样输入永远同样输出。模型负责改图，工具负责兜底，职责分离。
2. **退出码即 Agent 状态机**：`0` 收工 / `1` 按 `fix_hint` 改 / `2` 人工确认 / `3` 查环境。一个整数就能驱动任意模型的自修复闭环，可被 CI 直接消费。
3. **3 类协议族适配层覆盖 10 家厂商**：同一份 System Prompt、工具定义、退出码语义，渲染成 OpenAI function calling / Anthropic tool_use / Gemini functionDeclarations 三线格式。
4. **证据分级诚实机制**：`RUN-PROVED`（会话环境自动检出身份）/ `RUN-CLAIMED`（仅会话声明）/ `NO-KEY`（未实测）——不伪造任何模型身份。
5. **真实跨模型兼容 bug 捕获**：Qwen 会话暴露 Python ≤3.11 f-string 语法不兼容（已修 + 防回归）；混元会话暴露厂商 key≠会话代号（新增 `--identity-key` 解耦）；豆包会话暴露 SKILL.md 规则表缺 R7（已补全）。三个 bug 都是换模型实测才暴露的。

## 四、硬证据索引（评委可直接核验）

| 证据 | 文件 | 一句话 |
| --- | --- | --- |
| 真实 CLI 接入 | `demo/real_netlist.json` + `scripts/export_real_netlist.py` | `lceda-pro` 真实读网表，先 openDocument 激活文档 |
| 真实 Bug 捕获 | `tests/test_rules.py::TestCapacitorShort` | 真实 C2 短路被 R7 抓出并修复，双重测试锁定 |
| Fail-closed 安全审查 | `tests/test_failclosed.py` + `lceda_nilm/rules.py::_preflight` | 空网表→3、契约矛盾→2、注入转义、静默跳过可见；堵住"假 PASS" |
| 5 家模型实测 | `demo/*_run_evidence.json` + `docs/COMPAT_MATRIX.md` | 5 家环境检出身份、`[1,0]` 闭环、违规项一致 |
| 在线验证脚本 | `docs/VENDOR_VERIFY.md` + `scripts/verify_*.py` | 有 Key 时真实 HTTP 调用 → 解析 → 执行 → 回灌 |
| 连续开发 | `docs/DEVLOG.md` + GitHub 提交历史 | 从立项到 5 家实测逐条记录 |
| 30 秒复现 | `python scripts/quick_demo.py` | 无需 EDA / Key，clone 后 5 秒看到闭环 |
| CI | `.github/workflows/ci.yml` | 3 个 Python 版本自动跑全量测试 + 矩阵 |

## 五、边界（如实说明，反而加分）

- 只做静态网表契约检查，**不替代 ERC/DRC、不做仿真**；温升、噪声、保护速度需样机实测。
- 5 家 `RUN-PROVED` 是 WorkBuddy 会话接力取证；其余 5 家仅协议级离线覆盖，标 `NO-KEY`，不宣称实测。
- 在线 API 验证需自备 Key；无 Key 时脚本明确 `SKIP`，不发网络请求、不伪造结果。
- 契约里的网络名、引脚白名单需按实际工程填写，默认值是模板。

## 六、60 秒路演稿

> 我们做的是给 AI 画硬件装的一个"编译器"。电流互感器采集板，ERC/DRC 全绿不代表能上电——互感器没 TVS、ADC 没抗混叠、AI 编了个不存在的引脚，这些规则检查都不报，但板子打回来就是废板。
>
> 我们在真实工程里就抓到过一个：电容 C2 两端都接了 3V3，等于没接，ERC/DRC 完全看不出来。
>
> 做法是模型无关的确定性门禁：AI 负责改图，工具负责在交付前自检，7 条领域规则给出可执行的 fix_hint，退出码 0/1/2/3 直接当成 Agent 状态机——1 就按提示改，改完再跑，直到 0。
>
> 跨模型上，我们把同一份工具契约渲染成 3 类协议族，覆盖报名 10 家厂商；实测 5 家模型的会话环境自动检出身份、跑出完全一致的结果。更重要的是，换模型实测真的揪出了三个 bug：Python 版本语法、厂商 key 与会话代号不一致、文档规则表缺项——这正是多模型实测的价值。
>
> 评委 clone 后不用装 EDA，跑 `python scripts/quick_demo.py`，5 秒就能看到违规拦截到放行的完整闭环。仓库开源，欢迎拿你的板子试。

## 七、提交前检查清单

- [x] README 顶部徽章、30 秒体验、原理图截图齐全
- [x] `docs/ACCEPTANCE.md` 每条状态为 ✅
- [x] `docs/COMPAT_MATRIX.md` 是最新生成、5 家 RUN-PROVED
- [x] 5 份 `demo/*_run_evidence.json` 齐全
- [x] `demo/demo.mp4`（110 秒）+ `docs/DEMO_SCRIPT.md`
- [x] GitHub 仓库 PUBLIC；本地与远端 70 文件哈希一致
- [ ] CI 徽章绿色：配置已就绪（`.github/workflows/ci.yml` + 副本 `docs/CI_WORKFLOW.yml`），
      但当前 token 缺 `workflow` scope 无法由 API 写入，需在 GitHub 网页手动启用或换有权限的 token
      （本地已按该配置全步骤模拟通过）
