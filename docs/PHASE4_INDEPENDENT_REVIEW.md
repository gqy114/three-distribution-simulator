# 第四阶段独立审查、测试与交接总报告

> **独立审查结果，不替代正式技术决策。** 审查日期：2026-12-18（Asia/Shanghai）。
> 审查分支：`feature/phase4-audit-and-handoff`（基于 main `ae6dfea40ec954308049013aa1a018ff19f339fe`，独立 worktree `phase4-audit`）。
> 本轮不修改 `backend/`、`reference/`、`frontend/` 生产源码，不修改 Codex 分支/工作区，不推送 main、不合并 PR、不使用管理员权限绕过、不 force push / reset / clean；生产问题通过报告 + 独立复现测试 + 修复建议反馈。
> 详细专项报告：`ECONOMIC_MODEL_AUDIT.md`、`PERFORMANCE_BASELINE.md`、`FRONTEND_BACKEND_MAPPING.md`、`TEACHER_CONFIRMATION_SIMPLIFIED.md`、`PR4_REVIEW.md`。

## 1. 上下文恢复与三方一致性

### 1.1 本地/远端核实（实际命令）

- 工作目录：`C:/Users/juneg/Downloads`；Git 仓库根：`C:/Users/juneg/Documents/Codex/2026-12-08/three-distribution-simulator-git-codex-1/outputs/three-distribution-simulator`；origin：`https://github.com/gqy114/three-distribution-simulator.git`。
- 当前分支 `main`；HEAD = `ae6dfea40ec954308049013aa1a018ff19f339fe`；`origin/main` = 同一提交；工作区干净（`git status --short --branch` 仅 `## main...origin/main`）。
- 活跃 worktree：main 工作树；`C:/Users/juneg/.codex/worktrees/phase4/three-distribution-simulator`（`feature/phase4-backend-integration`，`b904823`，Codex 使用中，未触碰）；`pr6-frontend`（`pr6`，`d9993d8`）；本审查工作树 `phase4-audit`（`feature/phase4-audit-and-handoff`）。
- GitHub（gh 只读查询）：开放 PR 为 **#9**（`feature/phase4-backend-integration` → main，`b904823`，open、non-draft、MERGEABLE，CI `unittest` 与 `frontend-contract-integration` 通过）和 **#4**（`aidmkk-patch-1-1`，`ideal_review.md`，open、无 CI）；#5/#6/#7/#8 已 MERGED，#2/#3 标记 MERGED（随 #6），#1 CLOSED。main 最近 CI 记录（run `50082056485` 等）成功。
- 已读取：AGENTS、DSH_WORKFLOW、CURRENT_STATE/NEXT_TASKS/TECHNICAL_DECISIONS/CHANGELOG、MODEL_SPEC、PARAMETERS、MATHEMATICAL_MODEL、MODEL_ASSUMPTIONS、OPEN_QUESTIONS、ECONOMIC_RULE_CONFIRMATION、BACKEND_PHASE3_REPORT、POLICY_EXPERIMENTS 及 Dropbox 文件/操作日志。

### 1.2 Dropbox 交接文件版本不一致（P0 交接问题）

- 核查时 Dropbox：`CHANGELOG.md`、`DSH_OPERATIONS_LOG.md` 已更新至 12-18；`CURRENT_STATE.md`（正文仍为 2026-12-08/15 状态开头）、`NEXT_TASKS.md`、`TECHNICAL_DECISIONS.md`、`PR5_REVIEW_STATUS.md`（仍写“待批准/尚未合并”）及原规格副本停留在 12-15；无 `conflicted copy`/冲突文件。
- 已在本审查分支重构四份核心交接文档并新增 `PROJECT_INDEX.md`；Dropbox 按扩展清单同步（清单见 `PROJECT_INDEX.md` 与本报告 §2）；`PR5_REVIEW_STATUS.md` 顶部加“已合并（PR #5，merge commit `1e67b71`）— 归档”横幅并保留历史正文；`DSH_OPERATIONS_LOG.md` 只追加、不删除历史。
- 同步安全性：逐份核对来源与编码/换行；丢弃二进制/源码/密钥（不上传）；历史审查报告与操作日志保留；同步后逐份重读校验；云端上传证据见 §8。

## 2. 本轮修改的仓库文档与工具（均在 `feature/phase4-audit-and-handoff`）

- 交接：`CURRENT_STATE.md`、`NEXT_TASKS.md`、`TECHNICAL_DECISIONS.md`、`CHANGELOG.md`、`PROJECT_INDEX.md`、`README.md`。
- 审查报告：`docs/PHASE4_INDEPENDENT_REVIEW.md`（本文件）、`ECONOMIC_MODEL_AUDIT.md`、`PERFORMANCE_BASELINE.md`、`FRONTEND_BACKEND_MAPPING.md`、`TEACHER_CONFIRMATION_SIMPLIFIED.md`、`PR4_REVIEW.md`。
- 独立测试：`tests/test_phase4_audit.py`（独立 oracle；15 项 = 11 通过 + 4 expectedFailure 复现 AUD-01/02）。
- 工具：`scripts/phase4_audit_benchmark.py`（4 规模 × 6 负载，计时/内存分进程、首次+重复中位数、`--repo` 对比、profile）、`phase4_audit_snapshot.py`（主版本/优化版本数值快照对照）、`phase4_audit_pr9_verify.py`（API/缓存/追踪/教学解读/错误/动态分组验证）。
- 原始基线：`docs/phase4-audit-baseline.json` / `.csv`、`docs/phase4-audit-profile.json`（仓库内；不上传 Dropbox）。
- **未修改任何生产源码**（`backend/`、`reference/`、`frontend/` 无 diff；main 工作树保持干净）。

## 3. 独立运行的测试与结果

| 对象 | 实际命令 | 结果 |
| --- | --- | --- |
| main 既有测试 | `python -B -m unittest discover -s tests` | **126 项通过**（约 10.9s；2026-12-18 main 工作树实际运行） |
| 审查分支（main + 独立审计） | 同上（审查 worktree） | **141 项通过（expected failures=4）**（约 11.1s）；4 个 expectedFailure 即 AUD-01（2 项）、AUD-02（2 项）的复现 |
| 审查分支编译 | `PYTHONPYCACHEPREFIX=<temp> python -m compileall -q backend reference tests scripts` | 退出 0 |
| main 前端 | `npx tsc --noEmit`；`node node_modules/eslint/bin/eslint.js src vite.config.ts`；`node node_modules/vitest/vitest.mjs run`；`node node_modules/vite/bin/vite.js build` | tsc 0；ESLint 0；Vitest **9 文件 48 通过 + 1 跳过**；构建成功（有 >500kB chunk 警告） |
| PR #9 自有测试 | 隔离 venv（FastAPI 0.168.3/Pydantic 2.14.4/Uvicorn 0.58.0/httpx 0.29.0）+ `python -B -m unittest discover -s tests` | **137 项通过**（14.25s；含 API/缓存/追踪等；Starlette httpx 弃用警告） |
| PR #9 上的独立审计测试 | 独立 venv，PYTHONPATH 指向 PR #9 detached worktree 运行 `tests/test_phase4_audit.py` | **15 项：11 通过 + 4 expectedFailure**（AUD-01/02 在 PR #9 仍复现） |
| 主/优化数值对照 | `phase4_audit_snapshot.py --repo <main|PR #9>`，同 fixture 50 户 × 12 年、全部公共引擎面 | **52,183 个数值字段最大绝对差 0.0**；唯一差异为 `meta.repo` 路径字符串；结构键一致 |
| 真实 loopback HTTP | PR #9 `python -B -m scripts.phase4_http --fixture <temp>`（真实 uvicorn 本机端口） | 成功；50 年响应 **3,545,710 bytes**；`baseline/intervention` 各 51 快照；前 16 年（year 0..15）一致；第 16 年首次不同；含 `interpretation`/`capabilities`/`cache` |
| 真实 HTTP → 前端适配器 | 临时替换 main 前端夹具为上述 HTTP 输出，`VITE_BACKEND_INTEGRATION=true node node_modules/vitest/vitest.mjs run src/domain/backendFixture.test.ts`，随后恢复夹具 | **5 项通过**；main 工作树恢复干净（`git status` 无变更） |
| PR #9 API/缓存/追踪/教学解读/错误验证 | `phase4_audit_pr9_verify.py --repo <PR #9>` | **45 / 47 项通过**；2 项失败正是 PR9-01（policy `spending_fraction`/`wealth_basis` 被拒）的复现；另有 4 条 informational findings（PR9-02/03/04 与同一参数问题） |

> 说明：PR #9 测试初次运行遇到本机临时目录/`__pycache__` 权限的瞬态错误；显式设置 `TEMP/TMPDIR` 与 `PYTHONPYCACHEPREFIX` 后 137 项通过、compileall 退出 0（环境问题，不是代码失败）。本轮未运行真实教室投影/设备验收。

## 4. 审查发现汇总（统一格式；详细字段见专项报告）

**P0：0 项**（未发现已确认模型错误、账户不守恒、情景对比失真或重大数据错误；独立 oracle 对 main 核心规则验证通过）。
**P1：AUD-03、MAP-01、MAP-02、MAP-03、MAP-04、PR9-PERF-01**。
**P2：AUD-01、AUD-02、AUD-04、AUD-05、AUD-07、MAP-05、MAP-06、PR9-01、PR9-02、PR9-03、PR9-06**。
**P3：AUD-06、MAP-07、PR9-04**。

| 编号 | 级别 | 摘要 | 归属 | 状态 |
| --- | --- | --- | --- | --- |
| AUD-01 | P2 | `interaction_from_paths` 未校验初始账户/逐户初始储蓄 | Codex | 已运行（2 个 expectedFailure） |
| AUD-02 | P2 | `policy_analysis` 诊断漏报 `tax_threshold_schedule`/`donation_amount` 改动 | Codex | 已运行（2 个 expectedFailure） |
| AUD-03 | P1 | `aggregate_results.json` 的 `policyEffects` 只含干预水平、缺基准/效果，语义与 CSV 不符 | Codex | 已运行探针 |
| AUD-04 | P2 | 导出缺样本权重/人口/情景元数据 | Codex | 已运行探针 |
| AUD-05 | P2 | `weighted_quantile` 同收入整块塌缩/目标份额模式定位；无默认启用 | 负责人/前端/Codex | 已运行测试 + 只读 |
| AUD-06 | P3 | `reference/model.py` 仍是旧规格 oracle（无 2% 资产收益等） | Codex/DSH 文档 | 只读 |
| AUD-07 | P2 | 政策效果占比单位 `pp` 与顶层 `percentage_point` 不一致 | Codex | 只读 |
| MAP-01 | P1 | 正式入口 `main.tsx` 未注入 `loadSimulation`，生产构建仍 demo | 前端协作者 | 已运行/检查 |
| MAP-02 | P1 | 传导链 7 字段后端 main 未提供（仅 `savings` 已提供） | Codex + 前端 | 只读 |
| MAP-03 | P1 | 图一金额用总资产、占比用净财富，口径混用/图一指标待确认 | 负责人/老师 + 前端 | 只读 |
| MAP-04 | P1 | 响应缺 `capabilities`；税率/门槛控件未传导、标注“暂不影响曲线” | 前端 + Codex | 只读/测试 |
| MAP-05 | P2 | `wealthShare:null` 使适配器抛错、整页不可用（按图降级 vs fail-closed 策略待定） | 负责人/前端 | 只读/设计 |
| MAP-06 | P2 | demo 缺人口字段，开发预览纺锤显示不可用（未回退户数，符合口径） | 前端 | 已运行/检查 |
| MAP-07 | P3 | 后端逐帧 `taxThresholds` 未被前端消费 | 前端 | 只读 |
| PR9-PERF-01 | P1 | PR #9 性能优化后 3000 户 50 年仍未达 1/2/10 秒目标（详见 §5） | Codex/负责人 | 已实际测量 |
| PR9-01 | P2 | `/api/compare` policy 的 `spending_fraction`/`wealth_basis` 被 `Changes`/参数元数据接受却 422 拒绝 | Codex | 已运行（verify 2 项失败） |
| PR9-02 | P2 | `INVALID_MODEL` 错误把具体原因折叠为固定泛化消息 | Codex | 已运行探针 |
| PR9-03 | P2 | response `capabilities.supportedParameters` 仅 3 项，缺 `amount` 等 | Codex/前端 | 已运行探针 |
| PR9-04 | P3 | `parameters.templates[timing].changes` 写 `intervention_year`，但 `Changes` 不接受该字段；实际靠 policy 非空 + 顶层年 | Codex | 已运行探针 |
| PR9-06 | P2 | main 的 AUD-01/02/03/04/07 在 PR #9 仍存在（未修复） | Codex | 已运行/只读 |

> 发现完整字段（文件位置、依据、触发、输入示例、实际/预期、教学影响、修复建议、验证方法、已运行/仅设计）见各自专项报告。

## 5. 性能基线摘要（独立实测，详见 `PERFORMANCE_BASELINE.md`）

- 方法：虚拟 fixture seed=42（与 Codex benchmark 同口径）、50 年、六类负载；计时与内存分进程；首次运行与 3 次重复中位数分开；不启用 tracemalloc 计时；不改变样本/经济参数；硬件与 Python 版本记录在原始 JSON。
- 3000 户 50 年独立中位数（3 次重复；首次记录见报告；虚拟 fixture）：main single 14.29s / compare 29.46s / interaction 76.70s / batch 35.27s / stats 2.27s / json 40.45s；PR #9 **3.32s / 4.12s / 22.89s / 10.33s / 2.85s / 15.90s**（同脚本同 fixture；PR #9 相对 main 在主要负载约 2.5–7.1× 加速，3000 stats 0.8× 不作为回退/加速结论）。
- 峰值内存：3000 interaction main 318.6 → PR #9 240.3 MiB；compare 162.5→142.3 MiB；batch 163.0→142.5 MiB；single 94.1→94.2 MiB。
- **优化版未达到 PR #9 自报 3000 户 50 年目标（single 1s / compare 2s / interaction 10s）**；本机绝对数高于 Codex 报告（受环境/负载/测量方式影响），但两者均确认未达标。PR9-PERF-01（P1）成立；详细方法、4 规模×6 负载、原始 CSV/JSON、cProfile 热点与优化建议见 `docs/PERFORMANCE_BASELINE.md`。
- 缓存（PR #9 专项独立运行 `scripts.phase4_cache`，3000 户 50 年基准查找含键构造）：off 2.406s / 首次 miss 2.399s / 命中 3 次中位 0.0292s；命中仍需计算政策分支与展示指标；main 无跨请求缓存（基线无此项）。
- 说明：性能测量受本机负载/后台进程影响；本报告给出完整原始样本、环境与重复次数，不宣称跨机器绝对速度；任何“通过改样本/参数获得提升”的做法均未采用。

## 6. Codex PR #9 独立复审要点（head `b904823`，未合并）

### 6.1 已验证通过
- 137 项自有测试通过（隔离 venv）；compileall 通过；真实 loopback HTTP 50 年响应及前端适配器集成 5 项通过。
- 同 fixture 对照 main：**52,183 个数值字段最大绝对差 0.0**，包含双路径逐户对象/财富/流量、账户、分组历史/流动矩阵、不平等指标、交互、批量、时点对比、序列化/契约载荷、动态税档等值序列；未发现优化引入数值偏差。
- 独立审计测试在 PR #9 上通过（除已知 4 expectedFailure 与 main 相同）。
- API 验证通过项（45/47）：health/parameters、compare/reset/错误拒绝（未知字段、years 边界/布尔、非法 rates、负 intensity、未知 track、NaN、非 JSON 415）、cache miss→hit、policy 变化仍命中 baseline、seed/accounts/years 失效、缓存容量≤2、tracking 财富对账、流量盈余恒等式、year0 flows=null、interpretation low_mean 独立核对、ordinary/professional 同结果、动态分组逐帧追踪、busy 429 与健康检查、timing 非空 policy 200/空 policy 422 等。
- 未发现：NumPy/精度边界问题（PR #9 未引入 NumPy）；缓存跨样本/种子/账户/期限错误复用（抽样与代码检查未发现）；普通/专业模式不同引擎；追踪 ID 不稳定；错误百分比/百分点混用（interpretation 单位与独立核对通过）；教学模板硬编码结论/未经确认经济参数（PARAMETERS 默认值逐项核对：门槛/多数未确认参数无默认，税率/5%/2%/10% 等已确认；模板不自动填数值）。

### 6.2 PR #9 发现（统一字段摘要；详见下方及 verify 输出）
- **PR9-01（P2）policy 的消费比例/财富基数被拒**：
  - 位置：`backend/requests.py:Changes`（含 `spending_fraction`、`wealth_basis`）、`backend/interaction_analysis.py:92-107`（`_RULES_FIELDS` 缺这两项）、`backend/service.py:102-112`（`build_policy_scenario(..., allowed=ALLOWED_CHANGES)`）、`backend/experiments.py:ALLOWED_CHANGES` 含两项。
  - 触发：`POST /api/compare` `policy={"spending_fraction":0.5}` 或 `{"wealth_basis":"assets"}`；`/api/interaction` secondary 同类。
  - 实际：422 `INVALID_MODEL`（泛化消息），而 `rates`/`charity`/`medical_surplus` 200；`/api/parameters` 把它们列为可编辑 baseline.*，`Changes` 请求模型接受。
  - 预期：要么 policy/交互支持这两项（`build_policy_scenario` 纳入 `_RULES_FIELDS`/对应允许集合，保持引擎/实验一致），要么从 `Changes`/参数元数据中排除并明确说明；不能“schema 接受、运行拒绝”。
  - 教学影响：专业模式调整消费比例或收益基数时 HTTP 政策实验失败，误以为参数无效/服务故障。
  - 修复建议：Codex 将两项加入 policy 允许规则字段（若政策语义允许）并补 API/契约测试；或同步缩窄 schema/元数据/文档；返回具体错误。
  - 验证：`phase4_audit_pr9_verify.py` 的 policy_* 检查；补 `/api/compare` 200 + 结果变化测试。
  - 状态：已实际运行。
- **PR9-02（P2）错误信息过泛**：`backend/api.py:104-106` 将 ValueError/TypeError/KeyError/ArithmeticError 一律映射为固定 `INVALID_MODEL` 消息“请检查家庭、税档、政策年份、分组或账户配置”；例如 PR9-01、模板/参数校验细节均丢失。预期至少返回安全的具体原因（不泄露堆栈/内部路径）。已运行。
- **PR9-03（P2）capabilities 不完整**：`backend/service.py:134-136` 返回 `{"supportedParameters":["scenario","strength","intervention"]}`；`frontend/src/domain/parameterCapabilities.ts` 用该列表判断控件是否接线；`amount`（前端课堂字段、baseline 支持 `donation_yuan`）缺失；`capabilities` 与 `/api/parameters` 可编辑项（含 tax/spending 等）也不一致。预期能力声明与真实可请求参数一致，或明确映射规则；补前后端契约测试。已运行。
- **PR9-04（P3）timing 模板元数据不一致**：`backend/parameters.py:TEMPLATES` `timing.changes=["intervention_year"]`，但 `Changes`/`POLICY` 不接受 `intervention_year`，`service.calculate` 实际要求非空 policy + 顶层 `intervention_year`；`GET /api/parameters` 与 `API_CONTRACT.md` 的描述不一致，前端照元数据构造会 422。已运行。
- **PR9-05 / PR9-06（继承 main 发现）**：AUD-01（交互路径校验）、AUD-02（诊断漏报）、AUD-03（聚合 JSON policyEffects）、AUD-04（导出元数据）、AUD-07（占比单位 pp）在 PR #9 未修复；独立审计测试在 PR #9 上同样 4 expectedFailure；`exporters.py` 未被 PR #9 修改。详见 `ECONOMIC_MODEL_AUDIT.md`。
- **PR9-PERF-01（P1 性能目标未达成）**：PR #9 自报 3000 户 50 年优化复测中位 single 2.23s、compare 3.65s、interaction 15.78s（及 batch 7.85s、stats 1.76s、json 9.89s），相对其报告原版有加速但**未达 1/2/10 秒目标**；本轮独立同脚本测量见 `PERFORMANCE_BASELINE.md`（受本机负载影响，绝对值更高，但仍明显未达目标）。教学影响：3000 户 / 50 年交互 15s+、JSON 10s+，课堂实时交互仍需预计算/缓存或进一步优化；不影响经济模型正确性。修复建议：按 profile 热点优化逐户对象/分组/排序/序列化与交互四路径，或由负责人调整/接受性能目标；禁止改样本/参数换取虚假提升。状态：已实际测量（报告+原始 CSV）。

## 7. 需要交接的事项

### 7.1 必须交 Codex 修复（按优先级）
1. **AUD-03（P1）**：修复 `backend/exporters.py:372-383` `aggregate_results.json.policyEffects`：与 `policy_effects.csv` 一致地输出 baseline/intervention/effect（含 effectUnit/可用性）；补 JSON/CSV 一致性测试。
2. **AUD-07（P2）**：统一 `policy_analysis._group_effects` 占比效果单位（`pp` → `percentage_point` 或整体一致并同步文档/顶层 units）；补契约测试。
3. **AUD-01（P2）**：`interaction_from_paths`/`_validate_paths` 增加初始账户与逐户初始储蓄一致性校验（或明确修正文档承诺）；使 2 个 expectedFailure 通过。
4. **AUD-02（P2）**：`policy_analysis._changed_parameters` 识别 `tax_threshold_schedule`、`donation_amount`（含不可比较回调策略），使 2 个 expectedFailure 通过并补诊断。
5. **AUD-04（P2）**：导出补充加权户数/人口/情景/单位元数据（不导出逐户）；补测试。
6. **PR9-01/02/03/04（P2/P3）**：修复 policy `spending_fraction`/`wealth_basis` 契约不一致（或显式缩窄 schema 与参数元数据）；`INVALID_MODEL` 返回安全具体原因；`capabilities` 与参数/工作流一致；`timing` 模板元数据与实际请求一致。
7. **PR9-PERF-01（P1）**：继续优化或由负责人重新确认性能目标/验收口径；提供可重复独立基线对比。
8. **AUD-05/06（P2/P3，负责人/文档协同）**：`weighted_quantile` 明确目标份额实验模式、不作自然重分组默认；`reference/model.py` 文档说明非完整生产模型（不含 2% 资产收益等）。

### 7.2 必须交前端协作者
- **MAP-01（P1）**：在正式入口注入 `loadSimulation`，按 PR #9 集成指南 POST `/api/compare`；开发模式显式 fallback，正式构建禁止默认 demo；处理非 200/非法 JSON/AbortSignal。
- **MAP-02（P1）**：与 Codex 对传导链 7 字段（effectiveTaxRate、taxableIncome、taxPaid、socialSecurityFund、socialSecurityIncome、socialSecurityUse、propertyIncome）补齐或重新映射；保持单位校验。
- **MAP-03（P1）**：按负责人/老师确认的图一指标统一金额口径（总资产 vs 净财富）；确认前在金额/占比模式显示口径，避免混读。
- **MAP-04（P1）**：按 `capabilities` 与 `/api/parameters` 接入税率/门槛等参数请求映射；未接线项继续明确提示；补契约/参数传导测试。
- **MAP-05/06/07（P2/P3）**：明确 `wealthShare:null` 时按图降级还是整页 fail-closed；demo 可选择合成虚拟人口或保留不可用并说明；动态税档确认后再显示逐年门槛。
- 课堂投影、真实设备、深浅主题、三种视口与断网/可用性验收（本轮未执行）。

### 7.3 必须由项目负责人决定
- 是否合并 **PR #9**（建议：先由 Codex 修复 PR9-01/02/03/04 与 AUD-01/02/03/04/07 中涉及主干的项，再复审合并；不要使用管理员绕过或直接推 main；遵循分支保护/评审流程）。
- 本审查分支/PR 的合并与文档同步（是否将 INDEPENDENT_REVIEW 等纳入 main；是否将 Dropbox 扩展清单长期纳入）。
- **PR #4** 处理：建议不合并、仅保留讨论记录或关闭（详见 §9/PR4_REVIEW）。
- `weighted_quantile` 默认/推荐定位与是否增加同值诊断；图一总量指标与口径；性能目标（继续优化或调整 1/2/10 秒目标）；是否开放 HTTP 本地服务/部署范围。
- Dropbox 同步范围扩大后的维护责任与云端同步确认方式。

### 7.4 必须由老师确认
见 `docs/TEACHER_CONFIRMATION_SIMPLIFIED.md` 最短清单（C 类）：2% 资产收益基数与负财富；四档税档门槛/6 万免征额/税基（已确认五档税率不重复问，除非明确改动）；五组精确比例与阈值/是否每年重统计（仅统计不改资格）；阈值是否指数化及年率；社保结转 vs 全额补发/是否政府补差（第一版建议不补差/无利息）；消费率统一或分档/是否允许动用储蓄；捐赠基准 λ×M vs 收入×比例、是否设 30% 上限（已确认第一版无上限，建议保持）、流向/管理费；图一总量指标（净财富总量建议 vs 总资产当前 vs 外生 GDP）。老师未确认前不修改已确认参数/不写默认值。

## 8. Dropbox 同步与操作记录

- 扩展后的 Dropbox 文件清单与来源分支见 `PROJECT_INDEX.md`；本轮新增/更新：原 11 份规范/交接副本、4 份第三阶段文档、4 份 PR #9 待合并文档（标注来源/未合并）、6 份独立审查报告（文档头声明独立审查不替代正式技术决策）、`PROJECT_INDEX.md`、`PR5_REVIEW_STATUS.md` 归档横幅、`DSH_OPERATIONS_LOG.md` 追加记录。
- 本地 Dropbox 写入与云端同步分开说明：本地文件写入并逐份重读校验后，通过运行中的 Dropbox 客户端 `sync_history.db` 上传记录确认云端上传（见操作日志时间戳）；若无法确认则明确写“仅本地写入，云端未确认”。不上传源码/密钥/完整虚拟家庭数据/原始性能 CSV。
- 操作日志：`DSH_OPERATIONS_LOG.md` 记录本轮日期时间（北京时间）、操作人 DSH、分支/提交、审查范围、实际命令、测试结果、问题数量、是否修改源码、提交/推送/PR 状态、Dropbox 同步状态、下一步。

## 9. PR #4 处理建议（详见 `PR4_REVIEW.md`）

- PR #4 仅新增 21 行 `ideal_review.md`，基于 2026-12-14 旧实现；11 条意见中多条已实现/过时/转为待老师确认，缺少仓库依据与当前状态，无 CI；建议**不合并，仅保留为讨论记录（或由负责人关闭）**；若归档需重写为带日期/状态/已解决标注的历史评审。本轮未评论/关闭/合并。

## 10. 尚未执行的任务与原因

- 未修改生产源码/Codex 分支（任务限制；发现通过报告/测试反馈；PR #9 修复待 Codex）。
- 未合并任何 PR、未推 main、未使用管理员权限（任务限制）。
- 未在真实课堂投影/教室设备/完整浏览器进行验收（无设备/场景；前端正式接入尚未完成）。
- 老师确认待人工完成（C 类规则不能由工程代替）。
- PR #9 的修复与复查、独立审查 PR 的合并待负责人/Codex；若 Codex 在复审后推送新提交，需按新提交重新跑数值对照/复审（本报告针对 `b904823`）。
- 性能测量受本机后台负载影响；原始数据与环境已保留，跨机器绝对数需同机复测（脚本可重复运行）。
