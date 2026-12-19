# 项目索引（PROJECT_INDEX）

**项目名称**：三次分配动态仿真教学平台（Three Distribution Simulator）
**GitHub**：https://github.com/gqy114/three-distribution-simulator
**最后核查**：2026-12-19（Asia/Shanghai）
**当前 main**：`ae6dfea40ec954308049013aa1a018ff19f339fe`（未变化；本审查分支 `feature/phase4-audit-and-handoff` 基于此提交审查）
**当前阶段**：PR #5–#8 已合并 main；PR #9（`feature/phase4-backend-integration` → main，head **`11db25a`**，在 fe1751b 上小范围修复：交互重放/回调/摘要缓存/税率能力键/导出警告/文档）open、CI 通过、待审查未合并；独立审查 PR **#10**（`feature/phase4-audit-and-handoff` → main，https://github.com/gqy114/three-distribution-simulator/pull/10）本轮更新测试/报告并同步 Dropbox，待审查未合并；PR #4 待负责人处理。**PR #9 的 Phase 4.1 功能不属于 main 已具备功能。**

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
| `API_CONTRACT.md`、`PERFORMANCE_REPORT.md`、`PHASE4_BACKEND_REPORT.md`、`BACKEND_INTEGRATION_GUIDE.md`、`BACKEND_DATA_CONTRACT.md` | `docs/` 同名 | `feature/phase4-backend-integration`（PR #9，head **`11db25a`**） | **待合并（PR #9）**；4.1.2 已补税率/门槛/缓存/导出警告/复现说明，`BACKEND_DATA_CONTRACT` 单位已改 `percentage_point` |
| `PHASE4_1_FIX_REPORT.md`、`FRONTEND_BACKEND_FIELD_CONTRACT.md`、`FRONTEND_PHASE4_HANDOFF.md`、`phase41-results.json`、`phase412-results.json` | `docs/` 同名 | PR #9 `11db25a` | **待合并（PR #9）**；Codex Phase 4.1/4.1.2 交付/结果（Codex 自报，非独立结论） |
| `PHASE4_1_INDEPENDENT_REVIEW.md`、`PHASE4_1_ISSUE_TRACKER.md`、`PHASE4_1_PERFORMANCE_REVIEW.md`、`PHASE4_1_INTEGRATION_REVIEW.md`、`PHASE4_1_1_REVERIFY.md` | `docs/` 同名 | `feature/phase4-audit-and-handoff`（PR #10） | **独立审查结果（待合并；不替代正式技术决策）** |
| `ECONOMIC_MODEL_AUDIT.md`、`FRONTEND_BACKEND_MAPPING.md` | `docs/` 同名 | 审查分支（含 12-18 历史 + 12-19 Phase 4.1 追加） | 独立审查结果（待合并） |
| `PHASE4_INDEPENDENT_REVIEW.md`、`PERFORMANCE_BASELINE.md`、`TEACHER_CONFIRMATION_SIMPLIFIED.md`、`PR4_REVIEW.md` | `docs/` 同名 | 审查分支（12-18 历史；保留） | 独立审查历史（待合并） |
| `phase4_1-*.json`、`phase4_1_1-*.json` 证据 | `docs/` | 审查分支（PR #10） | 独立证据（聚合摘要/基准原始记录，不含逐户样本） |
| `PR5_REVIEW_STATUS.md` | Dropbox 原始文件 | 2026-12-15 历史内容 | 已合并归档（保留历史正文） |
| `DSH_OPERATIONS_LOG.md` | Dropbox 原始文件 | 持续追加 | 保留全部历史 |
| `REVIEW_2026-12-10_*.md` | Dropbox 历史审查 | 2026-12-10 | 保留历史 |

## 各 Agent 负责人

- **Codex**：生产实现、PR #9 修复/优化（当前 head `11db25a`）；不得把未确认参数写成默认。
- **DSH**：独立审查/测试/跨端上下文维护；工作分支 `feature/phase4-audit-and-handoff`（PR #10，独立 worktree），仅文档/测试/脚本/证据；不修改生产源码、不合并、不推 main、不使用管理员绕过、不 force push；发现通过报告/测试反馈 Codex。
- **前端协作者**：`frontend/` 正式接入 `loadSimulation`、税率能力键映射、帧级传导字段、不可用态与课堂设备验收（见 `NEXT_TASKS.md`、`PHASE4_1_INTEGRATION_REVIEW.md`）。
- **项目负责人**：PR #9/PR #10/PR #4 处理、性能差距是否接受、前端联调与课堂验收排期、工程/产品决策；不使用未经确认的经济规则。
- **老师**：确认 `TEACHER_CONFIRMATION_SIMPLIFIED.md` C 类经济口径；确认前保持显式配置/无默认。

## 尚未解决的问题（摘要，2026-12-19）

1. **老师待确认**：资产收益基数/负财富、税档门槛/免征额/税基、五组精确份额/阈值/重分组、阈值指数化、社保结转/补发/政府兜底、消费率/动用储蓄、捐赠基额/30% 上限/流向、图一总量指标（详见 `TEACHER_CONFIRMATION_SIMPLIFIED.md`）。
2. **11db25a 小范围复审**：P41-01～08 全部 **VERIFIED_FIXED**（旧 fe1751b 4 expectedFailure/1 显式 skip 复现，11db25a 全部普通通过）；P0=0、无新增 P1/P2/P3。详见 `PHASE4_1_1_REVERIFY.md`。
3. **历史问题状态**：AUD-02/03/04/05/07、PR9-01/02/03(后端)/04、PR9-06 归并 VERIFIED_FIXED；AUD-01 VERIFIED_FIXED（P41-01/02 已关闭）；AUD-06 NOT_FIXED(P3 文档边界)；PR9-05 VERIFIED_FIXED；**PR9-PERF-01 PARTIALLY_FIXED**（3000×50 新：single 0.867≤1s、compare 1.541≤2s、interaction 5.406≤10s、cache hit 51/42ms≤500ms 达成；summary HTTP 4.012s>3s 未达）。MAP-01/05/06/07 FRONTEND_PENDING、MAP-02 PARTIALLY_FIXED、MAP-03 PENDING_DECISION、MAP-04 PARTIALLY_FIXED（税率键已修，入口待前端）。
4. **PR #9 合并建议**：**APPROVE_WITH_CONDITIONS**（仅余 summary≤3s/负责人明确接受；建议顺序 PR #9 → PR #10）；**PR #10**：**APPROVE_WITH_CONDITIONS**（本轮提交后 CI/组合树已复核；建议 PR #9 后合并）。本次只给结论，不执行合并。
5. **PR #4**：建议不合并、仅保留讨论记录或关闭；本轮未评论/关闭/合并。

## 最新审查报告入口（Phase 4.1 / 4.1.2，2026-12-19）

- 审查 PR：#10 https://github.com/gqy114/three-distribution-simulator/pull/10
- **小范围复审（11db25a）**：`docs/PHASE4_1_1_REVERIFY.md`
- 总报告：`docs/PHASE4_1_INDEPENDENT_REVIEW.md`
- 问题闭环：`docs/PHASE4_1_ISSUE_TRACKER.md`
- 性能：`docs/PHASE4_1_PERFORMANCE_REVIEW.md`（Codex 自报 vs DSH；3000×50 旧/新；HTTP；目标；瓶颈/建议）
- 前后端集成：`docs/PHASE4_1_INTEGRATION_REVIEW.md`（真实 HTTP summary/full、前端临时副本、7 字段、三图、准备度）
- 历史报告：`PHASE4_INDEPENDENT_REVIEW.md`、`ECONOMIC_MODEL_AUDIT.md`、`PERFORMANCE_BASELINE.md`、`FRONTEND_BACKEND_MAPPING.md`、`TEACHER_CONFIRMATION_SIMPLIFIED.md`、`PR4_REVIEW.md`
- 测试/工具：`tests/test_phase4_audit.py`、`tests/test_phase4_audit_phase41.py`、`scripts/phase4_audit_phase41.py`、`phase4_audit_pr9_verify.py`、`phase4_audit_snapshot.py`、`phase4_audit_benchmark.py`、`phase4_audit_http_benchmark.py`
- 证据：`docs/phase4_1-audit-verification.json`、`phase4_1-engine-benchmark.json`、`phase4_1-http-benchmark.json`、`phase4_1-snapshot-comparison.json`；11db25a：`docs/phase4_1_1-audit-verification.json`、`phase4_1_1-engine-benchmark.json`、`phase4_1_1-http-benchmark.json`、`phase4_1_1-snapshot-comparison.json`

## 本轮验证摘要（2026-12-19）

- 旧 b904823 base 11 通过+4 expectedFailure；新 fe1751b Codex 147 通过、base 15/15 普通通过、Phase41 9 通过+4 expectedFailure（新发现）；verify 58/58；runner 旧/新兼容（新版 0 skipped；旧版 13 显式 skip）；compileall 通过。
- 旧新 snapshot 52,183 共同数值字段最大绝对/相对差 0.0；261 非数值变化（repo + 260 单位 pp→percentage_point）；新增 8,314/删除 0；P0=0；未新增未授权经济参数。
- 性能：3000×50 中位旧→新 single 1.026→1.066、compare 1.879→1.774、interaction 7.440→5.416、batch 3.772→2.753、stats 1.237→0.885、json 5.281→3.701（秒）；HTTP summary 5.312、full 5.444、cache hit 0.0483/0.0490；旧 legacy 9.095/hit 7.983。详见性能报告。
- 前端：main 默认 48 通过+1 跳过（tsc/ESLint/build 通过）；临时副本真实 HTTP full 53/53 通过、summary 52 通过+1 跳过；正式入口仍 demo；真实浏览器/课堂设备未验收。
- Dropbox：本轮同步文件数/回读/云端确认见 `DSH_OPERATIONS_LOG.md` 与最终交付；本地写入成功与云同步分别记录；保留历史。

## 11db25a 小范围复审摘要（2026-12-19 晚）

- 旧 fe1751b base 15/15；Phase41 14 项 = 9 通过 + 1 显式跳过 + 4 expectedFailure（四反例复现）；新 11db25a Codex 149 通过、base 15/15、Phase41 **14/14 普通通过**；verify 58/58；旧 main PR10 全量 155 = 137 通过 + 14 跳过 + 4 expectedFailure；组合 11db25a+审查分支 **178 项通过**、0 skip/0 expectedFailure；compileall 通过。
- 快照 56,801 共同数值最大绝对/相对差 0.0；新增 1,200 字段（含 `donor_bases`）、删除 0；非数值仅 `meta.repo`。
- 性能（3000×50 中位旧→新）：single 1.0235→0.8670、compare 1.6514→1.5415、interaction 5.4532→5.4055、batch 2.9669→2.9712、stats 0.8880→0.4871、json 3.6760→2.8933（秒）；HTTP summary 5.1415→4.0117、full 4.9967→4.3582；cache hit 50.3/73.8ms→51.1/42.0ms；summary 4.012s 仍>3s。详见 `docs/PHASE4_1_1_REVERIFY.md`。
- 前端：11db25a 真实 HTTP summary/full 3 户 50 年 51 帧（1,973,142 / 4,165,550 bytes）；临时前端副本 full 54/54、summary 53 通过+1 跳过；9 个税率/门槛控件键真实 `isParameterWired` 全部 true；正式入口仍 demo；真实浏览器/课堂设备未验收。
- Dropbox：DSH 本轮同步 11db25a 新文档/审查记录与操作日志（回读/云端确认见 `DSH_OPERATIONS_LOG.md`）；保留历史；不上传源码/凭据/完整逐户样本。
