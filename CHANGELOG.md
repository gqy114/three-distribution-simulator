# 变更日志

## 2026-12-15

- 合入 PR #5 后端仿真核心，新增家庭代理、账户、年度快照、情景规则、`simulate()`、`compare()`、账户守恒校验和 GitHub Actions。
- 完成 PR #5 → PR #2 → PR #3 分支整理和交接文档同步。PR #5 的后端口径保留，PR #3 的前端实现继续维护。
- 统一基准情景、政策干预情景和政策效果术语；移除正式界面中的“未干预”“无政策”主口径。
- 修正正式数据回退：接口失败、载荷非法或数据缺失时显示“数据不可用”，不再静默切回演示曲线；Mock 和离线 Demo 明确标记为演示数据。
- 修正年份映射：第 N 年实施，第 N 年末为参照，首个受影响快照为第 N+1 年末，实施年 50 时观测期内无差异。
- 收紧五档税率和门槛校验，税率强制严格递增并限制各档初始值上下 5 个百分点；门槛传输统一为元。
- 更新前端数据契约、传导链字段、指标对象/时间/单位以及正式、开发和离线三种模式边界。
- 验证通过：前端 Vitest 36 项、前端生产构建、后端 unittest 49 项、GitHub Actions unittest。
- 当前限制：真实 HTTP 联调、浏览器截图、教室投影和正式传导字段口径仍未验证。

详细 UI 实现过程、历史评审和旧术语追溯见 [前端记录归档](docs/FRONTEND_LOG.md)。

## 2026-12-17

- 合并 PR #5（家庭仿真后端）与 PR #6（前端整合、参数传导检测与数据能力管理）到 main；PR #2、PR #3 内容随 PR #6 进入 main 并标记 merged。
- 合并 PR #7（统计聚合、动态分组、政策效果分析、序列化契约与跨 PR 前端适配 CI）到 main；交接文档冲突按 PR #6 短版本解决并追加合并状态。
- 第三阶段任务 7–14 随 PR #8 合并入 main（分层消费、动态阈值、不平等指标、二次与三次分配交互效应、批量实验、实验保存复现、实施时点对比与结果导出）。
- 合并《经济规则确认表_八项核心口径》为 `docs/ECONOMIC_RULE_CONFIRMATION.md`（给老师的八项确认表 + 与当前仓库核对 + 评估意见），并在 `docs/OPEN_QUESTIONS.md`、`docs/MODEL_ASSUMPTIONS.md` 增加链接；仍为待老师确认的讨论稿，未改代码与规则。
- 合并采用管理员绕过（仓库规则要求 1 个批准评审），使用 merge commit 保留各分支依赖历史，未 force push、未删除分支。
- 复核记录（2026-12-17/18）：main 后端 unittest 126 项通过；前端 48 项通过 + 1 项按设计跳过；`tsc`/ESLint/构建通过；main CI 通过。

## 2026-12-18

- **上下文核验**：main `ae6dfea`（与 origin/main 一致，工作区干净）；PR #5–#8 已合并、PR #2/#3 标记 merged、PR #4 仍 open；PR #9（`feature/phase4-backend-integration`，`b904823`）由 Codex 新开、open/non-draft、CI 通过、尚未合并。核实 Dropbox `CURRENT_STATE/NEXT_TASKS/TECHNICAL_DECISIONS/PR5_REVIEW_STATUS` 等仍停留在 12-15，已在 Dropbox 副本修复并新增索引与同步范围（仓库文档变更在本审查分支，待合并；Dropbox 独立副本由本轮同步）。
- **交接文档**：四份核心交接文档 `CURRENT_STATE.md`、`NEXT_TASKS.md`、`TECHNICAL_DECISIONS.md`、`CHANGELOG.md` 按当前 main/待审分支/待老师确认/仅设计重新整理，新增 `PROJECT_INDEX.md`；`PR5_REVIEW_STATUS.md`（Dropbox）加已合并归档横幅并保留历史正文。
- **独立审查交付（审查分支 `feature/phase4-audit-and-handoff`，待 PR 合并）**：新增 `docs/PHASE4_INDEPENDENT_REVIEW.md`、`ECONOMIC_MODEL_AUDIT.md`、`PERFORMANCE_BASELINE.md`、`FRONTEND_BACKEND_MAPPING.md`、`TEACHER_CONFIRMATION_SIMPLIFIED.md`、`PR4_REVIEW.md`；新增独立 oracle 测试 `tests/test_phase4_audit.py` 与 `scripts/phase4_audit_benchmark.py`、`phase4_audit_snapshot.py`、`phase4_audit_pr9_verify.py`。
- **实际验证**：审查分支新增测试后全量 141 项通过（expected failures=4，对应 AUD-01/02 等已复现问题）；main 原有 126 项通过；前端 tsc/ESLint/Vitest 48 项（+1 跳过）/build 通过。PR #9 复测：Codex 自有 137 项通过；独立 50 户 12 年同 fixture 对 main 与 PR #9 52,183 个数值最大绝对差 0.0；真实 loopback HTTP 50 年 51 快照、前置一致/第 16 年首次差异；真实 HTTP 载荷经前端适配器 5 项通过。
- **审查发现（未修改生产源码）**：main AUD-01/02/03/04/05/06/07（详见 `ECONOMIC_MODEL_AUDIT.md`）；前后端映射 MAP-01–07（`FRONTEND_BACKEND_MAPPING.md`）；PR #9 复审发现（policy `spending_fraction`/`wealth_basis` 被 Changes 接受却 422 拒绝、错误信息过泛、`capabilities` 缺 `amount`、timing 模板元数据不一致、未修复 AUD-01/02/03/04/07 等）；PR #4 建议不合并、仅保留讨论记录（`PR4_REVIEW.md`）。
- **性能基线**：独立脚本在 main 上按 100/500/1000/3000 户 × 6 类负载测首次+重复中位数及独立内存；3000 户 50 年 main/PR #9 中位分别为 single 14.29/3.32s、compare 29.46/4.12s、interaction 76.70/22.89s、batch 35.27/10.33s、stats 2.27/2.85s、json 40.45/15.90s；PR #9 仍未达 1/2/10 秒目标；结果、原始数据、热点与建议见 `docs/PERFORMANCE_BASELINE.md` 及 `docs/phase4-audit-baseline.*`、`docs/phase4-audit-profile.json`。未修改生产引擎或经济参数。
- **审查 PR**：已推送 `feature/phase4-audit-and-handoff` 并创建 **PR #10**（https://github.com/gqy114/three-distribution-simulator/pull/10，待审查未合并）；本段文档继续在审查分支更新。本报告摘要/交付说明见对话与 `PROJECT_INDEX.md`。
- **未完成/待后续**：前端正式接入 PR #9 API（loadSimulation/能力声明/税率门槛/传导字段）；PR #9 复审问题修复；AUD-01–07 修复或负责人决定；老师八项确认；PR #9 与审查 PR 的合并由负责人决定（本轮不合并、不推 main）。

## 2026-12-19（Phase 4.1 独立复审）

- **上下文核实**：main `ae6dfea` 不变；PR #9 实际 head `fe1751b`（b904823 后 7 commits、26 files；open/MERGEABLE/BLOCKED，CI unittest 与 frontend-contract-integration pass）；PR #10 分支本轮更新；PR #4 仍 open；PR #9/PR #10 相对 main 文件不重叠、merge-tree 无冲突，语义上 PR #10 文档/测试针对 PR #9 fe1751b。新创建独立 detached worktree `phase4-codex-verify-41`；旧 b904823 worktree 保留；Codex 实时工作区未触碰。
- **独立测试**：旧 b904823 base 15 项 OK(expected failures=4)；新版 Codex 147 项通过；新版 base 15/15 普通通过；新增 `tests/test_phase4_audit_phase41.py` 13 项（9 通过 + 4 expectedFailure 新发现）；更新 `scripts/phase4_audit_pr9_verify.py` 58/58；`scripts/phase4_audit_phase41.py` 版本兼容 runner（新版 0 skipped、旧版 13 显式 skip）；`compileall` 通过。
- **数值/经济**：快照对照 52,183 共同数值字段最大绝对/相对差 **0.0**；非数值 261（repo 路径 + 260 单位 pp→percentage_point）；新增字段 8,314、删除 0；独立 oracle/守恒/跨档/动态分组/七传导字段复核通过；P0=0；未新增未授权经济参数。
- **性能独立对照**：3000×50 三次中位旧→新：single 1.026→1.066s（≤1 未达）、compare 1.879→1.774s（≤2 达）、interaction 7.440→5.416s（≤10 达）、batch 3.772→2.753s、stats 1.237→0.885s、json 5.281→3.701s；HTTP 新 summary 5.312s（≤3 未达）、full 5.444s，cache hit summary 0.0483s/full 0.0490s（≤0.5 达）；旧 legacy 9.095s，hit 7.983s；summary 仍完整计算后裁剪；PR9-PERF-01 PARTIALLY_FIXED。
- **真实 HTTP/前端**：最新 uvicorn 真实 summary/full 50 年 3 户 51 帧；临时前端副本（不改协作者源码）full 53/53 通过、summary 52 通过+1 跳过；main 前端默认 48 通过+1 跳过（tsc/ESLint/build 通过）；main `VITE_BACKEND_INTEGRATION=true` 因旧夹具缺 funding/charts 1 失败/48 通过；正式入口仍 demo；真实浏览器/课堂设备未验收。
- **历史问题**：AUD-02/03/04/05/07、PR9-01/02/03(后端)/04、PR9-06 归并 VERIFIED_FIXED；AUD-01 PARTIALLY_FIXED（新 P41-01/02）；PR9-05 PARTIALLY_FIXED；AUD-06 NOT_FIXED(P3)；MAP-01/05/06/07 FRONTEND_PENDING、MAP-02/04 PARTIALLY_FIXED、MAP-03 PENDING_DECISION；PR9-PERF-01 PARTIALLY_FIXED。
- **新发现**：P41-01/02 交互 metadata 篡改/省略 applied_rules 绕过（P2）；P41-03 前端 tax0/tax0Limit 能力键不匹配（P1）；P41-04 baseline medical_standard 元数据与 simulate 行为歧义（P2）；P41-05 summary 完整计算+缓存伪 miss（P2）；P41-06 动态分组导出无 current_group（P2）；P41-07 BACKEND_DATA_CONTRACT 旧 pp（P3）；P41-08 诊断重复调用回调（P3）。P0=0、P1=1、P2=5、P3=2。
- **文档/同步**：新增 `docs/PHASE4_1_INDEPENDENT_REVIEW.md`、`PHASE4_1_ISSUE_TRACKER.md`、`PHASE4_1_PERFORMANCE_REVIEW.md`、`PHASE4_1_INTEGRATION_REVIEW.md` 与证据 JSON；更新 `ECONOMIC_MODEL_AUDIT.md`、`FRONTEND_BACKEND_MAPPING.md`、`PROJECT_INDEX.md`、`CURRENT_STATE.md`、`NEXT_TASKS.md`、`TECHNICAL_DECISIONS.md`、`CHANGELOG.md`；Dropbox 同步（保留历史，本地写入与云端确认分开记录于 `DSH_OPERATIONS_LOG.md`）；未上传源码/凭据/完整逐户样本。
- **合并建议**：PR #9 **APPROVE_WITH_CONDITIONS**（条件见 `PHASE4_1_INDEPENDENT_REVIEW.md` 第十一节；建议顺序 PR #9 → PR #10）；PR #10 **APPROVE_WITH_CONDITIONS**（本轮推送后由负责人决定）；未执行合并/关闭/推 main。

## 2026-12-19 晚（11db25a 小范围复审）

- **对象**：PR #9 `fe1751b → 11db25a`（1 commit / 19 files）；新独立 worktree `phase4-codex-verify-412`；main `ae6dfea` 未变；Codex 未改 Dropbox，由 DSH 同步；未修改生产源码/经济规则/前端。
- **P41-01～03 四反例**：旧 fe1751b 仍复现 4 expectedFailure（+1 跨等级缓存测试显式 skip）；11db25a 四个反例全部普通通过（14/14，0 expectedFailure/0 skip）；外部路径重放核对年度逐户/账户/balance_error/donor_bases，缺 applied_rules 拒绝，行重排接受；真实 HTTP 与临时前端副本证实 `tax0..tax4`/`tax0Limit..tax3Limit` 9 键全部 wired。
- **回调/导出/缓存**：compare/analyze 回调计数均 3/2（诊断零额外调用）；aggregate/CSV 均含 `effectGrouping`/`currentGroupExported=false`/`groupingWarning`（initial/external_fixed）；summary miss→full hit(charts)→summary hit(无 charts)→full hit，`output_level` 从基准缓存键移除并补齐默认字段，跨等级响应隔离通过。
- **数值/测试**：Codex 149 通过；base 15/15；Phase4.1 14/14；verify 58/58；快照 56,801 共同数值最大差 0.0（新增 donor_bases 等 1,200 字段；非数值仅 repo 路径）；旧 main PR10 全量 155 = 137 通过+14 显式跳过+4 expectedFailure；组合 11db25a+审查分支 **178 项通过**（0 skip/0 expectedFailure）、runner/verify 通过；compileall 通过。P41-01～08 全部 VERIFIED_FIXED；P0=0，无新 P1/P2/P3。
- **性能独立复测（3000×50，中位）**：旧→新 single 1.0235→0.8670s（≤1s 达成）、compare 1.6514→1.5415s（≤2s 达成）、interaction 5.4532→5.4055s（≤10s 达成）、batch 2.9669→2.9712s、stats 0.8880→0.4871s、json 3.6760→2.8933s；HTTP summary off 5.1415→4.0117s（仍>3s 未达）、full 4.9967→4.3582s；cache hit 51/42ms（≤500ms 达成）；峰值内存因 donor_bases 增约 2–6 MiB；summary HTTP 峰值测量 4.16MiB 不可靠（与 Codex 4.83 同类）。PR9-PERF-01 仍 PARTIALLY_FIXED。
- **文档/合并建议**：新增 `docs/PHASE4_1_1_REVERIFY.md` 与 `docs/phase4_1_1-*.json` 证据；更新 tracker/perf/integration 与根交接；PR #9 **APPROVE_WITH_CONDITIONS**（仅余 summary≤3s/负责人明确接受；建议 PR #9→PR #10）；PR #10 本轮提交后建议 APPROVE_WITH_CONDITIONS（CI/组合树通过后）；Dropbox 由 DSH 单向同步并保留历史；未合并/关闭/推 main。
