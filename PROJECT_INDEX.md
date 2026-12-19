# 项目索引（PROJECT_INDEX）

**项目名称**：三次分配动态仿真教学平台（Three Distribution Simulator）
**GitHub**：https://github.com/gqy114/three-distribution-simulator
**最后核查**：2026-12-19（Asia/Shanghai）
**当前 main**：`ae6dfea40ec954308049013aa1a018ff19f339fe`（未变化；本审查分支 `feature/phase4-audit-and-handoff` 基于此提交审查）
**当前阶段**：PR #5–#8 已合并 main；PR #9（`feature/phase4-backend-integration` → main，head **`fe1751b`**，b904823 后修复/优化）open、CI 通过、待审查未合并；独立审查 PR **#10**（`feature/phase4-audit-and-handoff` → main，https://github.com/gqy114/three-distribution-simulator/pull/10）本轮更新文档/测试/报告并同步 Dropbox，待审查未合并；PR #4 待负责人处理。**PR #9 的 Phase 4.1 功能不属于 main 已具备功能。**

## 仓库与 Dropbox 的关系

- 源代码、测试、配置与 PR 以 **GitHub/本地 Git 仓库**为准（仓库根：`outputs/three-distribution-simulator`）。
- **Dropbox** 只保存项目交接/上下文 Markdown 的平铺副本；不是代码仓库，不存放源代码、凭据或完整虚拟家庭数据。同步方向为仓库/审查分支 → Dropbox 单向；Dropbox 独立内容（`DSH_OPERATIONS_LOG.md`、历史审查）保留不删除；同步后逐份回读，本地写入成功与 Dropbox 云端确认分别记录。

## 必读文件顺序

1. `AGENTS.md`（协作规范、术语、写入边界）
2. `DSH_WORKFLOW.md`（DSH 角色与交接流程）
3. `CURRENT_STATE.md`（当前有效状态）
4. `NEXT_TASKS.md`（未决规则与 Phase 4.1 任务/负责人/验收）
5. `TECHNICAL_DECISIONS.md`（老师确认/负责人决定/工程实现/待审查建议/历史）
6. `docs/MODEL_SPEC.md`、`docs/PARAMETERS.md`、`docs/MATHEMATICAL_MODEL.md`
7. `CHANGELOG.md`
8. `docs/OPEN_QUESTIONS.md`、`docs/MODEL_ASSUMPTIONS.md`、`docs/ECONOMIC_RULE_CONFIRMATION.md`
9. 审查入口：`docs/PHASE4_1_INDEPENDENT_REVIEW.md`（最新总报告）→ `PHASE4_1_ISSUE_TRACKER.md`、`PHASE4_1_PERFORMANCE_REVIEW.md`、`PHASE4_1_INTEGRATION_REVIEW.md`；历史 `docs/PHASE4_INDEPENDENT_REVIEW.md` 等

## 文档来源分支与状态（Dropbox 平铺副本同源）

| Dropbox 文件 | 仓库来源 | 来源分支/提交 | 状态 |
| --- | --- | --- | --- |
| `AGENTS.md`、`DSH_WORKFLOW.md` | 根目录同名 | main `ae6dfea` | 已合并 |
| `CURRENT_STATE.md`、`NEXT_TASKS.md`、`TECHNICAL_DECISIONS.md`、`CHANGELOG.md`、`PROJECT_INDEX.md` | 根目录同名 | `feature/phase4-audit-and-handoff`（PR #10，基于 `ae6dfea`） | **待合并审查分支**（本轮更新） |
| `MODEL_SPEC.md`、`PARAMETERS.md`、`MATHEMATICAL_MODEL.md`、`VISUALIZATION_SPEC.md`、`PROJECT_PLAN.md` | `docs/` 同名 | main `ae6dfea` | 已合并 |
| `ECONOMIC_RULE_CONFIRMATION.md`、`BACKEND_PHASE3_REPORT.md`、`OPEN_QUESTIONS.md`、`MODEL_ASSUMPTIONS.md` | `docs/` 同名 | main `ae6dfea` | 已合并 |
| `API_CONTRACT.md`、`PERFORMANCE_REPORT.md`、`PHASE4_BACKEND_REPORT.md`、`BACKEND_INTEGRATION_GUIDE.md`、`BACKEND_DATA_CONTRACT.md` | `docs/` 同名 | `feature/phase4-backend-integration`（PR #9，head **`fe1751b`**） | **待合并（PR #9）**；`BACKEND_DATA_CONTRACT` 单位旧 `pp` 见 P41-07 |
| `PHASE4_1_FIX_REPORT.md`、`FRONTEND_BACKEND_FIELD_CONTRACT.md`、`FRONTEND_PHASE4_HANDOFF.md`、`phase41-results.json` | `docs/` 同名 | PR #9 `fe1751b` | **待合并（PR #9）**；Codex Phase 4.1 交付/结果（Codex 自报，非独立结论） |
| `PHASE4_1_INDEPENDENT_REVIEW.md`、`PHASE4_1_ISSUE_TRACKER.md`、`PHASE4_1_PERFORMANCE_REVIEW.md`、`PHASE4_1_INTEGRATION_REVIEW.md` | `docs/` 同名 | `feature/phase4-audit-and-handoff`（PR #10） | **独立审查结果（待合并；不替代正式技术决策）** |
| `ECONOMIC_MODEL_AUDIT.md`、`FRONTEND_BACKEND_MAPPING.md` | `docs/` 同名 | 审查分支（含 12-18 历史 + 12-19 Phase 4.1 追加） | 独立审查结果（待合并） |
| `PHASE4_INDEPENDENT_REVIEW.md`、`PERFORMANCE_BASELINE.md`、`TEACHER_CONFIRMATION_SIMPLIFIED.md`、`PR4_REVIEW.md` | `docs/` 同名 | 审查分支（12-18 历史；保留） | 独立审查历史（待合并） |
| `phase4_1-*.json` 证据 | `docs/` | 审查分支（PR #10） | 本轮独立证据（聚合摘要/基准原始记录，不含逐户样本） |
| `PR5_REVIEW_STATUS.md` | Dropbox 原始文件 | 2026-12-15 历史内容 | 已合并归档（保留历史正文） |
| `DSH_OPERATIONS_LOG.md` | Dropbox 原始文件 | 持续追加 | 保留全部历史 |
| `REVIEW_2026-12-10_*.md` | Dropbox 历史审查 | 2026-12-10 | 保留历史 |

## 各 Agent 负责人

- **Codex**：生产实现、PR #9 修复/优化（当前 head `fe1751b`）；不得把未确认参数写成默认。
- **DSH**：独立审查/测试/跨端上下文维护；工作分支 `feature/phase4-audit-and-handoff`（PR #10，独立 worktree），仅文档/测试/脚本/证据；不修改生产源码、不合并、不推 main、不使用管理员绕过、不 force push；发现通过报告/测试反馈 Codex。
- **前端协作者**：`frontend/` 正式接入 `loadSimulation`、税率能力键映射、帧级传导字段、不可用态与课堂设备验收（见 `NEXT_TASKS.md`、`PHASE4_1_INTEGRATION_REVIEW.md`）。
- **项目负责人**：PR #9/PR #10/PR #4 处理、性能差距是否接受、前端联调与课堂验收排期、工程/产品决策；不使用未经确认的经济规则。
- **老师**：确认 `TEACHER_CONFIRMATION_SIMPLIFIED.md` C 类经济口径；确认前保持显式配置/无默认。

## 尚未解决的问题（摘要，2026-12-19）

1. **老师待确认**：资产收益基数/负财富、税档门槛/免征额/税基、五组精确份额/阈值/重分组、阈值指数化、社保结转/补发/政府兜底、消费率/动用储蓄、捐赠基额/30% 上限/流向、图一总量指标（详见 `TEACHER_CONFIRMATION_SIMPLIFIED.md`）。
2. **新发现 P41（PR #9 fe1751b）**：P41-03 **P1** 前端税率/门槛能力键（`tax0..tax4`/`tax0Limit..`）不在后端 supportedParameters，控件仍标未接入；P41-01/02 **P2** `interaction_from_paths` 保留 metadata 可篡改受影响年度结果/捐赠/省略 applied_rules；P41-04 **P2** `baseline.medical_standard` 元数据 `baselineEditable=false` 与 `/api/simulate` 接受 2000 不一致；P41-05 **P2** summary 仍完整计算后裁剪（HTTP 5.312s>3s）、基准缓存键含 output_level/默认表示伪 miss；P41-06 **P2** 动态分组导出无 current_group 口径；P41-07 **P3** `BACKEND_DATA_CONTRACT.md:137` 旧 `pp`；P41-08 **P3** 诊断重复调用逐户回调。详见 `PHASE4_1_ISSUE_TRACKER.md`。
3. **历史问题状态**：AUD-02/03/04/05/07、PR9-01/02/03(后端)/04、PR9-06 归并 VERIFIED_FIXED；AUD-01 PARTIALLY_FIXED（新 P41-01/02）；AUD-06 NOT_FIXED(P3)；PR9-05 PARTIALLY_FIXED；PR9-PERF-01 **PARTIALLY_FIXED**（single 1.066s>1s、summary 5.312s>3s；compare/interaction/cache hit 达标）。MAP-01/05/06/07 FRONTEND_PENDING、MAP-02/04 PARTIALLY_FIXED、MAP-03 PENDING_DECISION。
4. **PR #9 合并建议**：**APPROVE_WITH_CONDITIONS**（P41-03/P41-01/02/P41-04/06 及性能差距明确；建议顺序 PR #9 → PR #10）；**PR #10**：**APPROVE_WITH_CONDITIONS**（本轮推送后复核 CI/组合树；建议 PR #9 后合并）。本次只给结论，不执行合并。
5. **PR #4**：建议不合并、仅保留讨论记录或关闭；本轮未评论/关闭/合并。

## 最新审查报告入口（Phase 4.1，2026-12-19）

- 审查 PR：#10 https://github.com/gqy114/three-distribution-simulator/pull/10
- 总报告：`docs/PHASE4_1_INDEPENDENT_REVIEW.md`
- 问题闭环：`docs/PHASE4_1_ISSUE_TRACKER.md`
- 性能：`docs/PHASE4_1_PERFORMANCE_REVIEW.md`（Codex 自报 vs DSH；3000×50 旧/新；HTTP；目标；瓶颈/建议）
- 前后端集成：`docs/PHASE4_1_INTEGRATION_REVIEW.md`（真实 HTTP summary/full、前端临时副本、7 字段、三图、准备度）
- 历史报告：`PHASE4_INDEPENDENT_REVIEW.md`、`ECONOMIC_MODEL_AUDIT.md`、`PERFORMANCE_BASELINE.md`、`FRONTEND_BACKEND_MAPPING.md`、`TEACHER_CONFIRMATION_SIMPLIFIED.md`、`PR4_REVIEW.md`
- 测试/工具：`tests/test_phase4_audit.py`、`tests/test_phase4_audit_phase41.py`、`scripts/phase4_audit_phase41.py`、`phase4_audit_pr9_verify.py`、`phase4_audit_snapshot.py`、`phase4_audit_benchmark.py`、`phase4_audit_http_benchmark.py`
- 证据：`docs/phase4_1-audit-verification.json`、`phase4_1-engine-benchmark.json`、`phase4_1-http-benchmark.json`、`phase4_1-snapshot-comparison.json`

## 本轮验证摘要（2026-12-19）

- 旧 b904823 base 11 通过+4 expectedFailure；新 fe1751b Codex 147 通过、base 15/15 普通通过、Phase41 9 通过+4 expectedFailure（新发现）；verify 58/58；runner 旧/新兼容（新版 0 skipped；旧版 13 显式 skip）；compileall 通过。
- 旧新 snapshot 52,183 共同数值字段最大绝对/相对差 0.0；261 非数值变化（repo + 260 单位 pp→percentage_point）；新增 8,314/删除 0；P0=0；未新增未授权经济参数。
- 性能：3000×50 中位旧→新 single 1.026→1.066、compare 1.879→1.774、interaction 7.440→5.416、batch 3.772→2.753、stats 1.237→0.885、json 5.281→3.701（秒）；HTTP summary 5.312、full 5.444、cache hit 0.0483/0.0490；旧 legacy 9.095/hit 7.983。详见性能报告。
- 前端：main 默认 48 通过+1 跳过（tsc/ESLint/build 通过）；临时副本真实 HTTP full 53/53 通过、summary 52 通过+1 跳过；正式入口仍 demo；真实浏览器/课堂设备未验收。
- Dropbox：本轮同步文件数/回读/云端确认见 `DSH_OPERATIONS_LOG.md` 与最终交付；本地写入成功与云同步分别记录；保留历史。
