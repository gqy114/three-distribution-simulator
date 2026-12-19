# Phase 4.1.2（11db25a）小范围独立复审

**日期**：2026-12-19（Asia/Shanghai）  
**复审对象**：PR #9 `feature/phase4-backend-integration`，`fe1751b → 11db25a`（1 commit，19 files）；`11db25a` 实际 head `11db25a22ba67161814563a1aae50155c68252b3`（commit 时间 2026-12-19 17:55:45 +0800）。  
**对比基线**：上一轮独立复审 `fe1751b`；main `ae6dfea`；PR #10 `ba4f53b`（本轮在其上提交测试/报告更新后再验证）。  
**独立工作树**：`phase4-codex-verify-412`（`11db25a`，与 `fe1751b` 旧 worktree 分离；未改动 Codex 实时工作区、生产源码、经济参数/公式/资格；Codex 未修改 Dropbox，Dropbox 由 DSH 统一维护同步）。  
**证据**：`docs/phase4_1_1-audit-verification.json`、`phase4_1_1-engine-benchmark.json`、`phase4_1_1-http-benchmark.json`、`phase4_1_1-snapshot-comparison.json`。  
**结论摘要**：四个 P41-01～03 反例已在旧 `fe1751b` 复现、在 `11db25a` 独立验证修复；回调次数、动态导出警告、跨输出等级缓存隔离、独立性能与 PR #9/#10 组合兼容性均完成验证。**P0=0；此前 P41-01～08 全部关闭（VERIFIED_FIXED）**；`PR9-PERF-01` 仍为 **PARTIALLY_FIXED**（single 已≤1s，summary HTTP 仍 >3s）。PR #9 建议保持 **APPROVE_WITH_CONDITIONS**（唯一剩余条件：summary≤3s 或负责人明确接受；其余代码/集成条件已关闭）；PR #10 建议 **APPROVE_WITH_CONDITIONS**（合并顺序建议 PR #9 → PR #10）。未执行合并。

## 一、仓库与验证对象

- 本地/远端 main：`ae6dfea40ec954308049013aa1a018ff19f339fe`，工作区干净。
- PR #9：head **`11db25a`**，open、non-draft、MERGEABLE、BLOCKED；CI `unittest` pass、`frontend-contract-integration` pass（run 50473521867）；**未合并**。
- PR #10：审查前 head `ba4f53b`（open/MERGEABLE/BLOCKED，CI `unittest` pass、frontend integration skipping）；本轮提交测试/报告更新（最终提交见 PR 页面）；**未合并**。
- PR #4：仍 open；未操作。
- `11db25a` 变更文件（19）：`backend/exporters.py`、`inequality.py`、`interaction_analysis.py`、`parameters.py`、`policy_analysis.py`、`serialization.py`、`service.py`、`simulation.py`、`statistics.py`、`teaching.py`；`docs/API_CONTRACT.md`、`BACKEND_DATA_CONTRACT.md`、`FRONTEND_PHASE4_HANDOFF.md`、`PERFORMANCE_REPORT.md`、`PHASE4_1_FIX_REPORT.md`、`phase412-results.json`；`examples/phase4-response.json`；`scripts/phase4_http.py`；`tests/test_phase41.py`。
- 只读核对确认：未改变已确认经济公式/默认参数/政策资格，未修改 `frontend/` 或 DSH 分支；生产改动集中于外部交互重放、回调基数记录、摘要按需构建/缓存键、统计预加权优化、能力别名与导出警告。

## 二、P41-01～03 四个反例独立验证

**旧 `fe1751b` 复现**（使用上一轮审计套件，原 4 个反例仍是 expectedFailure）：
- `tests/test_phase4_audit_phase41.py` → `Ran 14 tests ... OK (skipped=1, expected failures=4)`：P41-01 metadata 篡改、P41-02 缺 `applied_rules`、P41-02b 篡改 S3 捐赠、P41-03 税率能力键缺失四个反例均复现；跨输出等级缓存新测试在旧版显式跳过。`tests/test_phase4_audit.py` 旧版仍 15/15（保留旧合成路径分支）。
- 旧版 Codex 测试/审计未发现被误删；旧版 `b904823` 历史 4 expectedFailure 仍可独立复现（上轮证据保留）。

**新 `11db25a` 独立验证**（原四个 expectedFailure 已转为普通回归并全部通过）：
1. **P41-01**：对合法 S0/S2/S3/S23 路径篡改受影响年度（干预年=1 的第 2 年）S2 家庭 tax/wealth/savings、账户、`donor_bases`、`balance_error` 均被拒绝；篡改 S3 donation 被拒绝；同一批家庭行重排后仍通过（按稳定 ID 比较）；`interaction_from_paths` 现在对每个情景调用 `_policy_path` 重放并逐年比较（`_same_year`：年份、账户、逐户 `household` 值、balance_error、donor_bases 排序），保留元数据的伪造结果不能绕过。
2. **P41-02**：`applied_rules=None` 或缺期初样本/账户/年份元数据被拒绝；`applied_rules` 校验不再以 `is not None` 跳过。
3. **P41-02b**：仅篡改 S3 受影响年度某户 `donation` 被拒绝。
4. **P41-03**：真实 HTTP `/api/parameters` 的 `supportedParameters` 与 `aliases` 包含 `tax0..tax4` → `rates.0..4`、`tax0Limit..tax3Limit` → `thresholds.0..3`；真实 HTTP 下临时前端副本 TypeScript `taxRateCapabilityKey(0..4)`、`taxLimitCapabilityKey(0..3)` 经 `isParameterWired` 全部为 true（临时测试 1/1 通过）；实际修改 policy rates/thresholds（如 `tax0` 降 0.01、`tax0Limit` 改 31000、`tax3Limit` 改 150001）经真实 HTTP 返回的干预税收与基准不同；`aliases` 与文档 `API_CONTRACT.md` 4.1.2 一致。
5. 附加：P41-04 `simulateBaselineEditable=true`、`baselineEditable=false`；`/api/simulate` 基准 `medical_standard=2000` 返回 200，`/api/compare` 同配置 422 `INVALID_EXPERIMENT`，与文档 4.1.2 一致。

**测试结果**：
- 新版 `11db25a`：Codex 自有 `unittest discover -s tests` **149 项通过**；`tests/test_phase4_audit.py` **15/15 普通通过**；`tests/test_phase4_audit_phase41.py` **14/14 普通通过**（0 expectedFailure、0 skip、0 unexpected success）；`scripts/phase4_audit_phase41.py --repo 11db25a` → `phase4.1.2, ok=true, base 15, phase41 14, skipped 0, expected_failures 0`；`phase4_audit_pr9_verify.py` **58/58，0 findings**；`compileall` 通过。
- 旧版 `fe1751b`：base 15/15 通过；phase41 14 项运行、9 通过 + 1 显式跳过（跨等级缓存新测试）+ 4 expectedFailure；runner `phase4.1.1, ok=true`；旧 main（audit 分支后端）全量 155 项 = 137 通过 + 14 显式跳过 + 4 expectedFailure（历史反例），不把跳过/expectedFailure 计为通过。
- 旧 main 兼容：`tests/test_phase4_audit_phase41.py` 在旧 main 上整类显式跳过（14 项），旧 main 仍 4 个历史 expectedFailure；不静默通过。

## 三、捐赠回调次数与动态分组导出警告

- **回调次数探针（独立计数）**：带计数器的 baseline/policy 捐赠回调，3 年、1 个高收入户、`intervention_year=1`；`compare` 后调用次数 `baseline=3, policy=2`（政策路径复用基准第1年前缀）；随后 `analyze_policy` 后仍为 **3/2**，诊断未再调用外部回调。`_changed_parameters` 读取年度 `AnnualResult.donor_bases` 实际记录；诊断检测到 year 2 `parameter_changed: donation_amount`，无非预期重复调用。记录显示只读 `donor_bases` 支持状态型回调的实际差异识别，同时结果数值与上轮完全一致（快照 56,801 共同数值差 0）。
- **动态分组导出警告**：`export_experiment_bundle` 的 `aggregate_results.json` 现在包含 `currentGroupExported=false`、`groupingWarning`（明确“仅导出固定组，未导出逐年展示组；动态分组请读取比较接口 policyEffects.current_group”）、`effectGrouping`（`initial` 或 `external_fixed`）；`policy_effects.csv` 每条记录包含 `effectGrouping`、`currentGroupExported=false`、`groupingWarning`。审计测试覆盖 `fixed_threshold` 记录、初始口径与显式传 `group_of` 的 `external_fixed` 口径，全部通过；API `policyEffects.current_group` 仍可读（动态展示组由 API 提供，未被静态导出冒充）。CSV/JSON 单位仍 `percentage_point`。
- 内存副作用：新增 `donor_bases` 增加年度快照内存（独立 3000×50 峰值约 +2～6 MiB），在可接受范围；未改变账户/数值/资格。

## 四、跨输出等级缓存隔离

- **真实 API / TestClient 独立验证**（同一 baseline，cache=true）：
  - 顺序 `summary → full → summary → full`：`cache` 状态为 `miss → hit → hit → hit`；summary 始终无 `charts`，full 始终有 `charts`；两等级共同经济字段（totalAssets/totalNetWealthWan/totalHouseholds/tax/donation/medicalTransfer/charityTransfer/socialSecurityFund/Use/medicalBalance/groups）逐值相同；`policyEffects` 仍按等级裁剪（summary 仅保留 current_group 四项；full 含 initial_group）；响应缓存不串等级。
  - 省略默认 `output_level` 后显式 `full`：基准路径命中 `hit`（`Baselines.get` 的键已排除 `output_level`，并用 `model_dump(include=fields)` 补齐默认值），full 仍返回 charts。
  - 基准变更的维度（seed、样本、权重、人数、储蓄、固定资产、扰动、账户、税率、税档、捐赠、消费、财富基数、年限、分组）仍按预期 miss/更新；不同 policy 共享基准但完整响应不串；调用方修改返回对象不污染缓存；上限（2 条基准/4 条响应、16MiB 响应预算）与淘汰/异常恢复测试通过；测试全部通过。
  - 残余观察：响应缓存键仍用 `model_dump_json(exclude_unset=True)`，显式/省略默认字段的**完整响应**可能各自缓存一次（基准路径仍命中，不影响正确性，属于极小性能残留，不另列缺陷）。

## 五、性能独立复测（3000 户 50 年）

环境同上一轮（Windows 11、Intel64 16 逻辑核、15.69 GiB RAM、CPython 3.14.6、venv FastAPI 0.168.3/Pydantic 2.14.4/Uvicorn 0.58.0）；固定 seed=42 fixture；engine 与 HTTP 分开、顺序运行、不并行；engine 计时/内存独立进程，重复 3 次；HTTP 完整响应体读取、独立 uvicorn 子进程。

### 5.1 Engine（秒，3 次中位；旧 fe1751b → 新 11db25a）

| 负载 | DSH 旧 | DSH 新 | 变化 | Codex 自报旧→新 | DSH 新峰值 MiB（旧→新） |
| --- | ---: | ---: | ---: | ---: | --- |
| single | 1.0235 | **0.8670** | **-15.3%** | 0.972→0.882 | 82.24（80.20→） |
| compare | 1.6514 | **1.5415** | -6.7% | 1.674→1.580 | 121.61（118.40→） |
| interaction | 5.4532 | **5.4055** | -0.9% | 5.781→5.419 | 203.68（197.23→） |
| batch | 2.9669 | **2.9712** | +0.1%（噪声） | — | 122.20（119.01→） |
| stats | 0.8880 | **0.4871** | **-45.1%** | — | 84.71（82.20→） |
| json（比较+序列化） | 3.6760 | **2.8933** | **-21.3%** | — | 138.01（132.65→） |

- 独立原始样本：新 single [0.884,0.858,0.867]、compare [1.617,1.527,1.541]、interaction [5.608,5.406,5.342]、batch [2.731,3.095,2.971]、stats [0.487,0.524,0.466]、json [2.905,2.889,2.893]；旧对应值见 `phase4_1_1-engine-benchmark.json`。
- 与 Codex 自报基本一致（single 0.867 vs 0.882；compare 1.541 vs 1.580；interaction 5.406 vs 5.419；绝对值受机器负载影响，旧版差异略大）；峰值内存因 `donor_bases` 略增 2–6 MiB，Codex 亦记录类似增长。

### 5.2 HTTP（3000 户 50 年，独立 uvicorn，含完整响应读取）

| 项目 | DSH 旧 fe1751b summary | DSH 新 11db25a summary | DSH 旧 full | DSH 新 full | Codex 新 summary | 目标 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 冷首请求 | 5.167s | 4.052s | 5.159s | 4.426s | — | — |
| cache=False 中位 | 5.141s | **4.012s** | 4.997s | **4.358s** | 5.385→4.311 | summary ≤3s |
| 首次填充 | 5.152s | 4.234s | 5.181s | 4.429s | 5.454→3.816 | — |
| 缓存命中中位（3 次） | 50.3ms | 51.1ms | 73.8ms | **42.0ms** | 61→40ms | ≤500ms |
| 响应 bytes | 1,994,807 | 1,995,193 | 4,163,656 | 4,164,042 | 约1.99/4.16MB | — |
| 服务峰值 MiB | 4.16* | 4.16* | 180.02 | 183.27 | 未可靠测得 | — |

\* summary 服务峰值由子进程监控/回退测得 4.16 MiB，明显低于核心进程（约 82 MiB），不可作为真实峰值；Codex 也记录 HTTP 峰值为 4.83 MiB 不可用；full 峰值 180–183 MiB 可作参考。属测量工具限制，不影响计时结论。

- **目标判定（新 11db25a，独立测量）**：single **0.867s ≤1s 达成**；compare **1.541s ≤2s 达成**；interaction **5.406s ≤10s 达成**；summary 完整 HTTP **4.012s >3s 未达**（约为目标 1.34×）；缓存命中 summary 51ms / full 42ms **≤500ms 达成**。
- **结论**：summary 按需构建、预加权统计、core_only 不平等使 summary HTTP 较旧版下降约 **22%**（5.141→4.012s）、stats -45%、json -21%、single -15%；但 summary 仍超 3s 目标（负责人尚未豁免），且仍有完整逐户路径/年度聚合/排序等成本。**PR9-PERF-01 维持 PARTIALLY_FIXED**；P41-05 原指“完整构造后裁剪/基准缓存键失配”的缺陷已关闭，剩余 summary 3s 目标作为独立性能条件跟踪。未修改生产代码。

## 六、PR #9 与 PR #10 合并兼容性

- 文件重叠：`git diff --name-only ae6dfea..11db25a` 与 PR #10 分支修改文件无交集；`git merge-tree --merge-base=ae6dfea 11db25a ba4f53b` 无冲突（结果树 `4a28cc...`）。
- 组合独立验证（独立 detached worktree `phase4-combined-412`，`11db25a` + 更新后的审查测试/脚本）：全量 **178 项通过**（149 Codex + 15 base + 14 Phase4.1），0 skip、0 expectedFailure、0 unexpected success；runner `phase4.1.2, base 15, phase41 14, skipped 0, expected_failures 0`；`phase4_audit_pr9_verify.py` **58/58**；`compileall` 通过；无冲突。
- 旧 main 兼容（PR #10 在 main `ae6dfea` 上）：全量 **155 项** = 137 通过 + 14 显式跳过 + 4 expectedFailure（历史反例），历史兼容仍成立；CI 需在 PR #10 推送后复核（本轮结果见最终交付/操作日志）。
- 结论：两 PR 可按 **PR #9 → PR #10** 顺序合并，无文件/测试冲突；PR #10 的 Phase 4.1.2 测试在旧 main 显式跳过、在合入 PR #9 后实际运行通过。

## 七、历史问题状态更新（本轮重点）

| 编号 | 上轮状态 | 本轮状态 | 证据 |
| --- | --- | --- | --- |
| P41-01 | NEW_FINDING(P2) | **VERIFIED_FIXED** | 旧 fe1751b expectedFailure 复现；11db25a 篡改 S2/S3、账户、donor_bases、balance_error 全部拒绝；行重排接受；`tests/test_phase4_audit_phase41.py` 普通通过 |
| P41-02 | NEW_FINDING(P2) | **VERIFIED_FIXED** | 缺 `applied_rules`/期初元数据被拒绝；普通回归通过 |
| P41-03 | NEW_FINDING(P1) | **VERIFIED_FIXED** | 真实 HTTP aliases + 前端临时副本 9 个控件键全部 `isParameterWired=true`（1/1 测试通过）；税率/门槛真实改变结果 |
| P41-04 | NEW_FINDING(P2) | **VERIFIED_FIXED** | `simulateBaselineEditable=true`/`baselineEditable=false`；simulate 200、compare 422；文档 4.1.2 明确单路径敏感性例外 |
| P41-05 | NEW_FINDING(P2) | **VERIFIED_FIXED**（缺陷） | summary 按需构建、基准缓存键排除 output_level 并补默认；跨等级隔离测试通过；summary 时间下降 22% 但 3s 目标见 PR9-PERF-01 |
| P41-06 | NEW_FINDING(P2) | **VERIFIED_FIXED** | aggregate/CSV 均含 `currentGroupExported=false`/`groupingWarning`/`effectGrouping`；initial 与 external_fixed 测试通过 |
| P41-07 | NEW_FINDING(P3) | **VERIFIED_FIXED** | PR #9 `BACKEND_DATA_CONTRACT.md:137` 已改 `percentage_point`；文档/API 一致 |
| P41-08 | NEW_FINDING(P3) | **VERIFIED_FIXED** | 回调计数 compare/analyze 均为 3/2（诊断零额外调用）；诊断仍识别 year2 donation 变化 |
| PR9-PERF-01 | PARTIALLY_FIXED(P1) | **PARTIALLY_FIXED** | single 0.867≤1s、compare 1.541≤2s、interaction 5.406≤10s、cache hit 42–51ms≤500ms 达成；summary HTTP 4.012s>3s 未达（负责人未豁免） |

- 旧 main/MAP 待前端项（MAP-01/02/03/05/06/07）本轮未变（PR #9 不改 `frontend/`）；MAP-04 的税率能力键部分已随 P41-03 关闭，但正式入口仍未接真实 API，仍为 PARTIALLY_FIXED/FRONTEND_PENDING。AUD-06 P3 旧参考内核边界未变。
- 新发现：**P0 0；无新增 P1/P2/P3 缺陷**；仅保留 PR9-PERF-01 性能条件及前端/负责人既有待办。

## 八、结论与建议

- **是否可关闭上轮全部 P1/P2 新发现**：**P41-01～08 全部 VERIFIED_FIXED**（上轮 P41-03 是唯一 P1，本轮已关闭）。PR #9 剩余条件仅为 **PR9-PERF-01** 的 summary≤3s 未达（single/compare/interaction/cache hit 均达标）。
- **PR #9**：**APPROVE_WITH_CONDITIONS**（或负责人明确接受 summary 3s 剩余差距后转为 APPROVE；建议顺序 **PR #9 → PR #10**）。合并后回归清单：`unittest discover -s tests`（合并后应 178 项通过）；`scripts/phase4_audit_phase41.py --repo <merged>`（0 skip/0 expectedFailure/0 unexpected success）；`phase4_audit_pr9_verify` 58/58；`phase4_audit_snapshot --compare` 数值差 0；真实 HTTP summary/full + 前端临时副本 controls/适配测试；CI 两项通过。
- **PR #10**：**APPROVE_WITH_CONDITIONS**（本轮提交测试/报告更新，CI 与组合树验证通过后；建议 PR #9 后合并并更新状态）。
- **PR #4**：仍建议不合并/仅保留记录或关闭；本轮未操作。
- **未执行/限制**：真实浏览器/教室投影/设备验收、老师 C 类经济规则确认、PR 合并；HTTP 峰值 summary 测量受限（4.16 MiB 不可用，已在报告标注）；本次 HTTP 性能重点为 3000×50，未重跑 100/500/1000 的 HTTP 全矩阵（上轮/Codex 已有历史数据）；Codex 侧未修改 Dropbox，Dropbox 由 DSH 本轮同步审查记录与 PR #9 文档并保留历史。
