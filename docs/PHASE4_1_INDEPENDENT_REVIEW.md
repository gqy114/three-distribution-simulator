# Phase 4.1 独立复审、交叉验证与交接同步总报告

**审查日期**：2026-12-19（Asia/Shanghai）
**独立审查人**：DSH（独立审查/测试/跨端上下文；未修改生产源码、未修改 Codex 工作区、未合并/关闭 PR、未推 main、未使用管理员绕过、未 force push）
**审查分支**：`feature/phase4-audit-and-handoff`（继续使用，PR #10，基于 main `ae6dfea`；本轮仅测试/脚本/文档/证据）
**审查对象**：PR #9 `feature/phase4-backend-integration`，从历史 `b904823` 到实际 fetch 的 head **`fe1751b`**（7 个提交、26 个文件）；PR #10 本身；main `ae6dfea`；前端 main 工作树（未修改）。
**证据文件**：`docs/PHASE4_1_ISSUE_TRACKER.md`、`PHASE4_1_PERFORMANCE_REVIEW.md`、`PHASE4_1_INTEGRATION_REVIEW.md`、`phase4_1-audit-verification.json`、`phase4_1-engine-benchmark.json`、`phase4_1-http-benchmark.json`、`phase4_1-snapshot-comparison.json`。
**本报告为独立审查结果，不替代正式技术决策。**

## 一、仓库与 GitHub 实际状态（阶段 A）

- 本地仓库根：`C:/Users/juneg/Documents/Codex/2026-12-08/three-distribution-simulator-git-codex-1/outputs/three-distribution-simulator`；origin 为 `https://github.com/gqy114/three-distribution-simulator.git`。
- **main**：`ae6dfea40ec954308049013aa1a018ff19f339fe`，与 origin/main 一致，工作区干净；仍无本地 HTTP 服务。
- **PR #9**：head **`fe1751b`**（`git fetch` 后核对；相对 `b904823` 新增 7 commit：`c42a5ee`、`b52faf2`、`a02ed7d`、`bf071a6`、`533cbd4`、`34b23c0`、`fe1751b`）；open、non-draft、MERGEABLE、GitHub 状态 BLOCKED（待评审）；CI `unittest` pass、`frontend-contract-integration` pass（run 50453103759）；**未合并**。
- **PR #10**：`feature/phase4-audit-and-handoff`，审查前 head `d61e11b`；本轮提交 `f7f1126` 后 open、non-draft、MERGEABLE、BLOCKED（待评审）；CI `unittest` pass（run 50463684827）、`frontend-contract-integration` skipping；**未合并**。
- **PR #4**：`0c51277`（`ideal_review.md`）仍 open；未评论/关闭/合并。
- **worktree**：main 工作树干净；`phase4-audit`（本分支）干净在 `d61e11b`；旧验证 worktree `phase4-codex-verify` 保留 `b904823`；新建独立 detached 验证 worktree `phase4-codex-verify-41` 在 `fe1751b`；Codex 实时 worktree `C:/Users/juneg/.codex/worktrees/phase4/three-distribution-simulator`（fe1751b）全程未触碰。
- **PR 重叠/依赖**：PR #9 修改 38 个文件（`b904823..fe1751b` 仅 26 个），PR #10 修改 19 个文件；当前两份 PR 相对 main 的修改文件**无重叠**，`git merge-tree` 无冲突；但存在语义/文档依赖：PR #10 的 Phase 4.1 审查文档与测试针对 PR #9 `fe1751b`；PR #10 测试通过运行时 feature detection 兼容旧 main。建议合并顺序见第十一节。
- **Dropbox 起始状态**：仍为 2026-12-18 同步版本（30 个 `.md`），无 conflicted copy；本轮审查结束后已更新（详见第十节与 `DSH_OPERATIONS_LOG.md`）。

## 二、独立测试结果（阶段 B/C/D/E）

### 2.1 汇总（不计“预期失败”或“跳过”为正常通过）

| 测试/运行 | 原始/总数 | 通过 | 失败 | 跳过 | 预期失败 | 意外成功 | 未执行 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| 旧 b904823：更新前/兼容 `tests/test_phase4_audit.py` | 15 | 11 | 0 | 0 | 4 | 0 | 0（4 个原始反例按预期复现） |
| 新版 fe1751b：Codex 自有 `unittest discover -s tests` | 147 | 147 | 0 | 0 | 0 | 0 | 0（含新增 `test_phase41.py` 10 项） |
| 新版 fe1751b：兼容后 `tests/test_phase4_audit.py` | 15 | 15 | 0 | 0 | 0 | 0 | 0（原 4 反例均普通通过） |
| 新版 fe1751b：`tests/test_phase4_audit_phase41.py` | 13 | 9 | 0 | 0 | 4 | 0 | 0（4 expectedFailure = 新发现 P41-01/02/02b/03） |
| 旧 b904823：Phase 4.1 专项文件（显式版本兼容） | 13 | 0 | 0 | 13 | 0 | 0 | 0（旧版无这些 API/依赖；不是通过） |
| 审查分支本机旧/新 runner（`scripts/phase4_audit_phase41.py`） | — | 新版 15+13、旧版 15+13 | — | 旧版 13 显式跳过 | 新版 4（新发现） | 0 | 0 |
| 更新后 `scripts/phase4_audit_pr9_verify.py`（新版） | 58 | 58 | 0 | 0 | — | — | 0（旧版历史结果 45/47 已记录；旧版脚本契约不再适用） |
| main 后端 `unittest discover`（历史基线，2026-12-18/19 复核） | 126 | 126 | 0 | 0 | 0 | 0 | 0 |
| 审查分支全量（旧 main 上） | 141 | 126+11=137 | 0 | 0 | 4 | 0 | 0 |
| main 前端默认 Vitest | 49 | 48 | 0 | 1 | — | — | 0（`VITE_BACKEND_INTEGRATION=true` 时 main 现有夹具缺 funding/charts，1 失败/48 通过，见集成报告） |
| 临时副本：真实 HTTP full + 现有前端测试 + Phase41 适配 | 53 | 53 | 0 | 0 | — | — | 0 |
| 临时副本：真实 HTTP summary + 现有测试（默认 env）+ Phase41 适配 | 53 | 52 | 0 | 1 | — | — | 0（full-only 集成用例按设计跳过） |
| 编译检查 | — | — | — | — | — | — | 新版 `compileall` exit 0；旧版 compileall 未在旧 worktree 写 pycache（使用隔离缓存） |

### 2.2 实际命令与结果

- 旧 b904823：`PYTHONPATH=<old> <venv-python> -B tests/test_phase4_audit.py` → `Ran 15 tests ... OK (expected failures=4)`；新 fe1751b 同文件 → `Ran 15 tests ... OK`。
- 新版：`<venv-python> -B -m unittest discover -s tests` → `Ran 147 tests ... OK`；`python -m compileall -q backend reference tests scripts` exit 0。
- 新版 Phase 4.1：`PYTHONPATH=<new> <venv-python> -B tests/test_phase4_audit_phase41.py` → `Ran 13 tests ... OK (expected failures=4)`；新 `scripts/phase4_audit_phase41.py --repo <new>` → `ok: true`，base 15、phase41 13、skipped 0、unexpected successes 0；旧 b904823 runner → `phase: legacy, ok: true`，base 4 expected failures、phase41 13 skipped（显式原因）。
- 新版接口检查：`<venv-python> -B scripts/phase4_audit_pr9_verify.py --repo <new>` → **58/58 checks passed，0 findings**（含 policy model 422 UNSUPPORTED_POLICY、baseline model 生效、timing 元数据/请求、capabilities、错误、缓存、追踪、解释、动态分组、busy/health 等）。
- 快照对照：`phase4_audit_snapshot.py` 在 b904823/fe1751b 各生成 50 户×12 年全公共引擎快照；compare 模式 → 共同数值字段 **52,183**，**最大绝对差 0.0、最大相对差 0.0**；非数值变化 261 条 = `meta.repo` 1 条 + **260 个单位标识 `pp→percentage_point`**；新增字段 8,314 个（opening/applied 元数据、新诊断/效果字段等），删除字段 0。详见 `phase4_1-snapshot-comparison.json`。
- 未执行：浏览器页面真实截图/课堂投影/三种视口/深浅主题/真实设备验收；旧版 b904823 的旧接口脚本兼容运行未作为新版通过依据；公网/其他系统未做压力测试（未授权）。

## 三、数学模型与冻结经济规则结论（阶段 D）

1. **已确认经济规则未变化**：对比 `b904823` 与 `fe1751b` 全公共引擎 52,183 个原有数值字段最大绝对差 **0.0**、最大相对差 0.0；对比 `fe1751b` 与独立 oracle 测试（家庭 Agent、5% 劳动复利、2% 期初财富收益、总资产/净财富显式基数、储蓄+固定资产−负债=净财富、中间三组约 30% 逐户负债/两端 0、五级累进 5/10/20/30/35% ±5pp 严格递增、跨档捐赠税前扣除且第一版无额外上限、仅高收入捐赠、λ、实际税收 10% 专项、暂定 1500 受可用资金约束、三账户守恒、基准保留三次分配、no_redistribution 仅敏感性）全部通过；未发现 P0 数值/资金守恒/情景语义错误。
2. **无未授权新经济参数**：diff 与默认值/参数元数据对照未发现新增未经老师确认的经济假设或默认值；`spending_fraction`/`wealth_basis` 保持显式配置并仅作为模型假设初始化；`weighted_quantile` 仍为目标份额实验模式，不改变政策资格。
3. **浮点/校验优化**：`_annual_tax`/`audit_tax`/分组历史复用/前缀统计/不平等节税复用等优化通过原有及新增跨档、加权、三账户、动态税档、动态分组、Gini 独立对照；旧新数值零差；三账户与 household flows 独立核对（含实际 tracking 加权重算）通过。
4. **仍需注意的模型/可信度边界**：
   - 核心数值对常规 HTTP API 计算路径可信；但公开 Python `interaction_from_paths` 的元数据可被保留而篡改受影响年度结果/省略 `applied_rules`（P41-01/02，P2），影响 Python 路径/导出结果的校验可信度；HTTP `/api/interaction` 内部自算路径不受该绕过影响。
   - 政策诊断对传入的有副作用 Python 回调会重复调用（P41-08）；API 的 JSON 数组/标量输入不涉及。
   - `reference/model.py` 仍为旧收入口径（AUD-06 P3）；本轮未把它当完整生产收入 oracle。
   - 老师待确认的资产收益基数/负财富、门槛/免征额/税基、分组比例、指数化、社保结转/兜底、消费、捐赠上限/流向、图一指标等仍未授权修改；保持显式配置/无默认。
5. **资金守恒/重复计算**：独立 tracking 加权复核三账户与 `tax/donation/medical/charity` 守恒、`medicalBalance` 余额递推通过；`propertyIncome` 已包含在初次收入中并满足 `income = labor + property`，未发现重复计入；七个传导字段口径及第 0 年不可用均符合 `FRONTEND_BACKEND_FIELD_CONTRACT.md`（见集成报告）。

## 四、历史问题闭环摘要

完整表、证据、剩余风险见 `docs/PHASE4_1_ISSUE_TRACKER.md`。摘要：

- **已独立验证修复**：AUD-02（诊断补全）、AUD-03（聚合效果行）、AUD-04（权重/人口/元数据与复现边界）、AUD-05（同值诊断/模式说明）、AUD-07（percentage_point 统一）、PR9-01（模型参数权限）、PR9-02（结构化中文错误/无泄露）、PR9-03（capabilities 后端侧）、PR9-04（timing 元数据）；PR9-06（归并/无独立缺陷）。
- **部分修复**：AUD-01（原账户/储蓄反例已拒绝；残留 P41-01/02 元数据完整性绕过）、PR9-05（继承项，其余构成项已关闭）、PR9-PERF-01（性能改善但 single/summary 未达目标）、MAP-02（后端字段补齐；前端未接帧级）、MAP-04（能力后端完成；前端税率键/入口未接）。
- **未修复/待外部**：AUD-06（P3 旧参考内核文档边界）、MAP-01（正式入口仍 demo）、MAP-03（图一口径待老师/负责人）、MAP-05/06/07（前端待办）、PR4（负责人处理）。
- **新发现**：见第六节；新发现的 expectedFailure 不计为通过。

## 五、性能独立对照摘要

详细表、原始三次样本、Codex 自报差异解释、profile/优化建议见 `docs/PHASE4_1_PERFORMANCE_REVIEW.md`。

- **3000 户 50 年 Engine（旧 b904823 → 新 fe1751b，三次中位）**：single 1.026→1.066s（目标≤1s：未达）；compare 1.879→1.774s（≤2s：达）；interaction 7.440→5.416s（≤10s：达）；batch 3.772→2.753s；stats 1.237→0.885s；json 5.281→3.701s。峰值 RSS 下降（interaction 240→197MiB，json 183→131MiB 等）。
- **HTTP（3000 户 50 年，完整响应读取）**：summary 5.312s（目标≤3s：未达）、full 5.444s；缓存命中 summary 0.0483s、full 0.0490s（目标≤500ms：达）；旧 legacy 9.095s、命中 7.983s、225MiB 级。summary 体积 1,994,806 bytes，full 4,163,656 bytes。
- **Codex 自报 vs DSH**：方向一致，绝对值受机器/负载/进程环境影响明显（如旧 interaction Codex 10.599s vs DSH 7.440s；旧 full HTTP 13.150s vs DSH 9.095s；新 single Codex 1.042s vs DSH 1.066s）；双方均确认 single 与 summary HTTP 未达目标。不可用跨机绝对值替代同机对照；本报告采用同机同脚本旧/新相对变化。
- **剩余瓶颈**：summary 仍完整计算后裁剪（5.31s vs 5.44s，体积减半但时间几乎不变）；基准缓存键含 `output_level` 且 `exclude_unset` 导致 summary/full/显式默认请求的伪 miss；逐户对象/扫描/序列化仍是主要成本。
- **结论**：PR9-PERF-01 = PARTIALLY_FIXED；已达成部分目标，剩余 single≤1s（约超 6.6%）与 summary≤3s（约 1.77×）需继续优化或由负责人明确接受，不得通过改样本/参数制造达标。

## 六、新发现问题（P0–P3）

| 编号 | 级别 | 摘要 | 位置 | 是否阻断合并 |
| --- | --- | --- | --- | --- |
| P41-01 | P2 | 受影响年度结果/捐赠篡改可保留 metadata 绕过 `interaction_from_paths` 校验 | `backend/interaction_analysis.py:158-212` | 否（条件） |
| P41-02 | P2 | `applied_rules=None` 被接受，规则审计可省略 | `backend/interaction_analysis.py:323-326` | 否 |
| P41-03 | P1 | 前端税率键 `tax0..tax4`/`tax0Limit..` 不在后端 `supportedParameters`，税率/门槛控件仍显示未接入 | `frontend/src/domain/taxBrackets.ts:136-142`、`App.tsx:313-338`、`backend/parameters.py:326-343` | **是**（前端正式联调条件） |
| P41-04 | P2 | `baseline.medical_standard` 元数据 `baselineEditable=false`，但 `/api/simulate` 接受 2000 并按之计算，compare 422 | `backend/parameters.py:63`、`errors.py:105-113` | 否 |
| P41-05 | P2 | summary 仍完整计算后裁剪；基准缓存键含 output_level/默认表示导致伪 miss；summary 5.31s 未达 3s | `backend/service.py:65,194-238,271-298` | 否（与 PR9-PERF-01 P1 关联） |
| P41-06 | P2 | 动态分组导出只有 initial/external_fixed 口径，不导出 current_group；`effectGrouping="initial"` 与 record dynamic grouping 易误读 | `backend/exporters.py:369` | 否 |
| P41-07 | P3 | `BACKEND_DATA_CONTRACT.md:137` 仍写旧 `pp`，与实现 `percentage_point` 不一致 | `docs/BACKEND_DATA_CONTRACT.md:137` | 否 |
| P41-08 | P3 | 诊断重复调用逐户捐赠回调（compare 3/2 次 → analyze 后 6/5 次），非纯回调有副作用风险 | `backend/policy_analysis.py:208-233`（223-225） | 否 |

**P0：0；P1：1（P41-03）；P2：5；P3：2。** 另有历史未关闭 P1（PR9-PERF-01）与前端待办；完整最小输入/实际/预期/影响/修复/回归见追踪表。未发现生产经济公式错误、资金不守恒或重大数据错误（P0=0）。

## 七、前端接入准备度

详见 `docs/PHASE4_1_INTEGRATION_REVIEW.md`。

- **是否可以开始正式前后端联调**：**可以开始**（后端 7 个接口、错误契约、summary/full、缓存基本稳定，真实 HTTP summary/full 已被现有适配器在临时副本读取；full 53/53 通过、summary 52 通过+1 跳过）；但需按条件同步处理 P41-03、MAP-01/02、P41-04/06 等。
- **已稳定接口**：`GET /api/health`、`GET /api/parameters`、`POST /api/simulate`、`POST /api/compare`、`POST /api/interaction`、`POST /api/experiments`、`POST /api/export`；summary/full 共同指标一致；错误码中文/无内部泄漏；缓存命中完整 HTTP 约 48–49ms（≤500ms）。
- **需前端调整**：
  1. `frontend/src/main.tsx:7` 注入真实 `loadSimulation`（当前仍 `<App />` → 默认 demo，MAP-01）；接入 AbortSignal、错误/不可用态，不静默回退 demo；
  2. 传导字段：组级读取 5 个字段；`socialSecurityFund`/`socialSecurityUse` 改从**帧级**读取，组级保持 unavailable；`medicalBalance` 帧级（MAP-02）；
  3. 税率/门槛控件：按 `tax0..tax4`/`tax0Limit..` 与后端 `rates`/`thresholds` 建立明确映射或后端补能力键（P41-03）；否则继续显示“暂不影响曲线”；
  4. `wealthShare:null` 按图降级或 fail-closed 策略（MAP-05）；demo 缺人口字段（MAP-06）；动态税档展示待老师确认（MAP-07）；
  5. 图一总量口径（总资产 vs 净财富）待老师/负责人确认（MAP-03），确认前 UI 标注口径；动态分组导出显示需求与 P41-06 对齐。
- **阻断三张图真实展示的问题**：MAP-01（正式入口默认 demo）；MAP-02 前端未接帧级社保收支；P41-03 税率/门槛能力键不匹配；MAP-03 图一口径未确认；MAP-05 空份额导致整页失败。
- **课堂演示条件**：**尚不具备**。虽然真实 HTTP summary/full 适配器测试通过，但正式入口未接真实 API、真实浏览器/教室设备/投影/三视口/深浅主题/断网与不可用态未验收、老师尚未确认部分经济规则、且 single≤1s/summary≤3s 未达目标。**适配器测试不能替代页面/课堂验收**。

## 八、下一轮 Codex 修复任务（可直接执行）

| 编号 | 优先级 | 文件 | 修改要求 | 验收条件 |
| --- | --- | --- | --- | --- |
| P41-01 | P2 | `backend/interaction_analysis.py` | 校验受影响年度结果与元数据/规则一致性；至少重算/核对关键收入、税款、捐赠、账户守恒或结果摘要；拒绝保留元数据但篡改 S2/S3/S23 结果 | `test_p41_01`、`test_p41_02b` 由 expectedFailure 转为普通通过；合法四情景仍通过；性能影响可接受 |
| P41-02 | P2 | `backend/interaction_analysis.py` | 缺 `applied_rules` 的路径拒绝或走显式 legacy 入口；不再以 `is not None` 静默跳过 | `test_p41_02` 普通通过；旧版 legacy 兼容策略有明确测试 |
| P41-03 | P1 | `backend/parameters.py` 和/或 `frontend/src/domain/taxBrackets.ts` + 契约文档 | 统一能力键：后端 supportedParameters 增加 `tax0..tax4`/`tax0Limit..tax3Limit` 映射，或前端按 `rates`/`thresholds` 键映射；文档写明 | 真实 HTTP 下 `isParameterWired(tax0/tax0Limit)` 为 true；改变税率/门槛请求结果变化；前后端契约测试通过 |
| P41-04 | P2 | `backend/parameters.py` / `errors.py` / 文档 | 明确基准 medical_standard 权限：simulate 若允许敏感性基准则 metadata/文档显式标为单路径特例；否则 simulate 也拒非 1500 | 参数权限矩阵覆盖 simulate/compare；文档一致；不破坏已确认规则 |
| P41-05 | P2 | `backend/service.py`、`serialization.py`/`policy_analysis.py` | 按需构建 summary（避免完整计算后裁剪）；基准缓存键排除 output_level 并归一化默认字段；保留响应缓存按完整请求隔离 | summary 3000×50 HTTP ≤3s（或明显下降并解释）；真实缓存探针证明同基准跨 output_level 复用且不串响应；测试全部通过 |
| P41-06 | P2 | `backend/exporters.py` | 导出支持 initial/current_group 双口径或显式 `currentGroupExported:false` 与原因/警告；不再把 dynamic grouping 的 initial 导出默默等同当前组 | 动态分组导出测试核对 initial 与 current 差异；元数据/CSV/JSON 明示口径 |
| P41-07 | P3 | `docs/BACKEND_DATA_CONTRACT.md` | 把残留 `pp` 改为 `percentage_point` 并保留旧版迁移说明 | 文档与 API_CONTRACT/测试一致 |
| P41-08 | P3 | `backend/policy_analysis.py`、文档 | 缓存/复用逐户回调值，避免诊断重复调用；文档明确纯回调要求 | 回调调用次数探针通过（无副作用重复）；诊断结果不变 |
| PR9-PERF-01 | P1 | 性能相关（同 P41-05 + 对象/扫描优化） | 继续优化或由负责人明确接受 single/summary 差距；不得改样本/参数冒充达标 | 同 fixture 独立脚本复测；single≤1s、summary≤3s 达标，或负责人书面接受剩余差距 |

**不要重复安排已独立验证通过的任务**：AUD-02/03/04/05/07、PR9-01/02/03（后端）/04 及 AUD 账户/储蓄原反例已关闭；PR9-06 已归并。历史遗留 AUD-06 为 P3 文档边界（非本轮 Codex 必须改代码项；保持旧参考内核用途说明）。

## 九、项目负责人与老师待决定事项（分开）

### 工程/产品决策（负责人）
1. PR #9 合并与条件（见第十一节）；是否要求先关闭 P41-03/P41-05 或接受条件/性能差距；PR #9 与 PR #10 合并顺序。
2. PR #10 合并与最终审查分支文档同步；PR #4 处理（建议不合并/保留讨论记录或关闭）。
3. 正式前端接入排期与责任：P41-03 能力键归属（后端补键或前端映射）、MAP-01/02/05/06 前端修复；课堂设备/浏览器验收计划。
4. 性能验收：single ≤1s 与 summary ≤3s 未达；继续优化（P41-05 按需 summary）或明确接受剩余差距；课堂使用是否依赖缓存命中。
5. 动态分组导出是否需要 current_group 口径（P41-06）；`summary` 是否作为正式前端默认等级。
6. 缓存/复现与部署范围：本地 HTTP 无持久队列/单计算任务；是否扩展；Dropbox 同步范围维护。

### 经济规则/教学决策（老师，均为 C 类；未确认前保持显式配置/无默认）
- 2% 收益基数（总资产/净财富建议）及负财富收益；四档门槛/6 万免征额/税基/资产收益是否单列；五组精确比例/阈值与年度重分组（仅统计）；阈值指数化/通胀；社保结转 vs 全额补发/政府兜底/专户利息；消费率统一或分档/是否允许负储蓄；捐赠基额 λ×M vs 收入×比例、第一版无额外 30% 上限（已确认规则不重问）、公益流向/管理费；图一总量指标（居民净财富建议/总资产/外生 GDP）；`weighted_quantile` 教学定位。详见 `TEACHER_CONFIRMATION_SIMPLIFIED.md`。

## 十、Dropbox 与 GitHub 同步结果

- **Git/PR**：审查分支提交 **`f7f1126672ec13d29c5ca5f650f3aedd66640bdf`**（`test: Phase 4.1 independent review, compatibility tests and handoff`）已普通 push 到 `origin/feature/phase4-audit-and-handoff`；PR #10 仍 open/MERGEABLE/BLOCKED，CI `unittest` pass（run 50463684827）、`frontend-contract-integration` skipping；PR #10 正文已更新 Phase 4.1 摘要。PR #9 head `fe1751b` 未变（open/MERGEABLE/BLOCKED，两项 CI pass）；PR #4 仍 open；main 本地/远端 `ae6dfea`、工作区干净。未合并/关闭 PR、未推 main、未使用管理员绕过、未 force push。
- **Dropbox 同步**：本轮新增/更新 **24 份**同步文件 + `DSH_OPERATIONS_LOG.md` 追加（共 **25 份**；Dropbox 现有 **38 个 `.md` + 5 个 `.json` = 43 个文件**）：5 份根交接、2 份更新审查、4 份 Phase 4.1 报告、4 份证据 JSON、PR #9 9 份文档/结果（含 `BACKEND_DATA_CONTRACT`、`PHASE4_1_FIX_REPORT`、`FRONTEND_BACKEND_FIELD_CONTRACT`、`FRONTEND_PHASE4_HANDOFF` 等）、以及操作日志。每份副本已标注来源分支/提交/待合并或独立审查状态；保留原 30 个历史文件、`REVIEW_2026-12-10_*`、`PR5_REVIEW_STATUS` 历史；同步前备份；无 conflicted copy。
- **回读与云端**：本地写入后逐份回读（UTF-8、无混合换行、标注、关键词、无 `](docs/` 残留），并查询运行中的 Dropbox `sync_history.db` 确认上传（16:14:28–16:15:24 共 25 个唯一文件，`DSH_OPERATIONS_LOG.md` 续传 16:16:20；无 blocked/冲突）。本地写入成功与云端确认分别记录在 `DSH_OPERATIONS_LOG.md`（新增 16:10/16:12/16:16/16:18 条目，保留全部历史）。未上传源码、凭据或完整逐户样本。
- **说明**：本轮审查分支仅文档/测试/脚本/证据；未把未合并的 PR #9 内容描述为 main 已具备；本次未执行合并/关闭/推 main。

## 十一、最终合并建议（截至本报告；不实际执行合并）

- **PR #9（`feature/phase4-backend-integration`，head `fe1751b`）**：**APPROVE_WITH_CONDITIONS**。
  - 建议合并顺序：**PR #9 → PR #10**（先合入后端，再合入更新后的审查/测试/交接 PR，使 PR #10 的 Phase 4.1 测试在 `main` 上实际运行而非仅跳过；两 PR 当前无文件冲突）。
  - 必要条件（合并前或合并时明确）：
    1. 处理 **P41-03（P1）**：与前端协作者统一 `tax0..tax4`/`tax0Limit..` 能力键或前端按 `rates`/`thresholds` 映射，并补契约测试（否则前端税率/门槛联调仍被阻断）。
    2. 处理 **P41-01/02（P2）**：交互路径不得仅凭 metadata 放行篡改结果，`applied_rules` 不再可省略；保留合法反例通过。
    3. 处理/明确 **P41-04、P41-06**（权限/导入导出口径）；**P41-05/PR9-PERF-01**：继续优化 summary/缓存至目标，或由负责人明确接受 single≤1s 与 summary≤3s 的剩余差距（报告须保留实测数据）。
    4. 更新 **P41-07** 旧 `pp` 文档、说明 **P41-08** 纯回调约束；`BACKEND_DATA_CONTRACT`/评审文档同步。
    5. 合并后回归清单：`python -B -m unittest discover -s tests`（含 PR9 147 + 审查 base/Phase41）；`scripts/phase4_audit_phase41.py --repo <merged>`（0 skipped、仅余已接受的 expectedFailure 或全部转为通过）；`scripts/phase4_audit_snapshot.py --compare old new` 数值差 0；`phase4_audit_pr9_verify` 全通过；真实 HTTP summary/full fixture + 前端临时副本测试；CI `unittest`、`frontend-contract-integration`。（PR #9 本身不新增前端业务；前端页面验收仍归前端协作者。）
  - 条件未满足前不执行合并；不得用管理员绕过/直接推 main/force push。
- **PR #10（`feature/phase4-audit-and-handoff`，本轮更新后提交）**：**APPROVE_WITH_CONDITIONS**（文档/测试/工具自身通过旧 main 与组合模拟后可合并；建议在 PR #9 后合并并更新状态，若先合并需明确 Phase 4.1 测试在旧 main 上显式跳过、文档标注 PR #9 仍未合并）；条件：CI 通过、合并前/后对 PR #9 组合树跑全部测试、`CHANGELOG`/`CURRENT_STATE` 不把待合并内容写成 main 已有、Dropbox 与 PR head 一致。
- 本次只提供审查结论，不执行合并。PR #4 建议不合并（仅保留讨论记录或关闭）。
