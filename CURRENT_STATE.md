# 当前项目状态

> Dropbox 副本来源：审查分支 `feature/phase4-audit-and-handoff`（待合并 PR #10，基于 main `ae6dfea`）。独立审查/交接内容，状态以 GitHub 与 `PROJECT_INDEX.md` 为准。
**核查日期**：2026-12-19（Asia/Shanghai）
**main**：`ae6dfea40ec954308049013aa1a018ff19f339fe`（`main` 与本地 `origin/main` 一致；工作区干净）
**独立审查分支**：`feature/phase4-audit-and-handoff`（PR #10，基于 main `ae6dfea`；本轮更新测试/脚本/文档并同步 Dropbox；待审查未合并）
**已核实方式**：`git fetch` / `git rev-parse` / `git status` / `git worktree list` / `gh pr list` / `gh pr checks` / 实际测试/HTTP/前端临时副本/独立基准；不照抄 Codex 自报或旧文档结论。

## 一、当前有效状态（截至 2026-12-19）

### 已合并到 main（未变化）
- PR #5（后端核心）、PR #6（前端整合/参数传导/数据能力）、PR #7（统计/动态分组/政策效果/契约）、PR #8（第三阶段任务 7–14）均已合并 main；PR #2/#3 随 #6 标记 merged。
- main 后端 126 项测试通过；前端 main 工作树默认 `tsc`/ESLint/构建通过，Vitest 9 文件 **48 项通过 + 1 项跳过**（49）；`main` 仍无本地 HTTP 服务、无 `capabilities`、传导字段仍缺（MAP-02 main 侧）、正式入口仍 demo（MAP-01）。
- 前端 main 工作树 `VITE_BACKEND_INTEGRATION=true` 时现有集成用例 **1 失败/48 通过**：旧夹具 `backend-payload.json` 缺 `funding`/`charts`；这是夹具陈旧，不作为真实后端通过依据；未修改前端。
- 已确认经济规则与 12-18 一致，未因 Phase 4.1 审查修改；`reference/model.py` 仍是旧收入口径（AUD-06 P3，未修复，仅局部 oracle）。

### 未合并的开发分支（PR #9）
- **PR #9**：`feature/phase4-backend-integration` → main，实际 head **`fe1751b`**（b904823 后新增 7 commits、26 files），open、non-draft、MERGEABLE、BLOCKED（待评审）；CI `unittest` pass、`frontend-contract-integration` pass（run 50453103759）；**尚未合并**。
- 本轮独立复审（b904823 → fe1751b）:
  - **测试**：Codex 自有 **147 项通过**；兼容后 `tests/test_phase4_audit.py` **15/15 普通通过**（旧 b904823 为 11 通过+4 expectedFailure）；新增 `tests/test_phase4_audit_phase41.py` **13 项：9 通过 + 4 expectedFailure**（新发现 P41-01/02/02b/03）；更新后 `phase4_audit_pr9_verify.py` **58/58 通过、0 findings**；`compileall` exit 0。旧版 runner 仍可复现旧 4 expectedFailure 且新专项显式跳过 13 项。
  - **数值/模型**：b904823 vs fe1751b 同 fixture 50 户×12 年 **52,183 个共同数值最大绝对差 0.0、最大相对差 0.0**；非数值变化 261（`meta.repo` + 260 单位 `pp→percentage_point`）；新增字段 8,314、删除 0；独立 oracle/守恒/跨档/动态分组/传导字段复核通过；**P0 = 0**。
  - **历史问题**：AUD-02/03/04/05/07、PR9-01/02/03（后端）/04、PR9-06 归并 **VERIFIED_FIXED**；AUD-01 **PARTIALLY_FIXED**（原反例已关闭，但 metadata 可被篡改受影响年度结果/省略 `applied_rules`，见 P41-01/02）；PR9-05 继承项 PARTIALLY_FIXED；AUD-06 NOT_FIXED（P3）；PR9-PERF-01 **PARTIALLY_FIXED**；MAP 见下。
  - **新发现**：**P0 0；P1 1（P41-03 税率能力键不匹配）；P2 5（P41-01/02/04/05/06）；P3 2（P41-07/08）**。详见 `docs/PHASE4_1_INDEPENDENT_REVIEW.md` 与 `PHASE4_1_ISSUE_TRACKER.md`。
  - **性能**：3000 户 50 年三次中位（旧→新）：single 1.026→1.066s（>1s 未达）、compare 1.879→1.774s（≤2s 达）、interaction 7.440→5.416s（≤10s 达）、batch 3.772→2.753s、stats 1.237→0.885s、json 5.281→3.701s。HTTP 新 summary 5.312s（>3s 未达）、full 5.444s；缓存命中 summary 0.0483s、full 0.0490s（≤500ms 达）；旧 legacy 9.095s、命中 7.983s。summary 仍完整计算后裁剪（P41-05）；Codex 自报与 DSH 绝对值有环境/负载差异，但均确认 single 与 summary 未达。详见 `PHASE4_1_PERFORMANCE_REVIEW.md`。
  - **真实 HTTP/前端**：3 户 50 年 summary/full 真实 HTTP 51 帧；临时前端副本（不改协作者源码）full 现有+适配测试 **53/53 通过**，summary 默认 **52 通过+1 跳过**；适配器可读 51 帧/五组/能力声明；5 个组级传导字段可读，帧级 fund/use 未接入；`tax0/tax0Limit` 能力键未接通；正式入口仍 demo。**可开始正式联调；尚不具备课堂演示条件**。
- **PR #10**：`feature/phase4-audit-and-handoff`，open、non-draft、MERGEABLE、BLOCKED；本轮更新测试/脚本/报告/交接并推送（提交见 PR 页面）；CI 待本轮推送后复核；**尚未合并**。
- **PR #4**：`aidmkk-patch-1-1`（`ideal_review.md`）仍 open；建议不合并、仅保留讨论记录或关闭（见 `docs/PR4_REVIEW.md`）；本轮未评论/关闭/合并。

### 当前限制/仍未完成
- 前端正式入口 `frontend/src/main.tsx:7` 仍 `<App />` 未注入 `loadSimulation`（MAP-01 未修复）；真实页面/教室投影/设备验收未执行；前端未修改。
- 传导字段：后端 PR #9 已提供 5 组级+帧级社保字段/medicalBalance；前端 `backendTimeline.ts:7-15` 仍只从组级读 7 字段（组级 fund/use 明示 unavailable），需前端改读帧级（MAP-02 后端完成、前端待改）。
- 参数能力：后端 capabilities/OpenAPI/元数据/实际校验基本一致；但前端税率/门槛键 `tax0..tax4`/`tax0Limit..` 不在 supportedParameters（P41-03 P1）；`baseline.medical_standard` 元数据与 `/api/simulate` 行为歧义（P41-04 P2）。
- 图一口径（总资产 vs 净财富）仍待老师/负责人确认（MAP-03 PENDING_DECISION）；`wealthShare:null` 时前端仍抛错（MAP-05）；demo 缺人口字段（MAP-06）；动态税档前端未消费（MAP-07）。
- Python 公开 `interaction_from_paths` 可保留 metadata 篡改受影响年度结果/省略 applied_rules（P41-01/02 P2）；诊断会重复调用逐户回调（P41-08 P3）；`BACKEND_DATA_CONTRACT.md:137` 仍写旧 `pp`（P41-07 P3）。
- 性能：single ≤1s、summary HTTP ≤3s 未达；需继续优化或负责人明确接受（PR9-PERF-01 P1）。
- 老师 C 类经济规则仍未确认（见 `docs/TEACHER_CONFIRMATION_SIMPLIFIED.md`）；未确认前保持显式配置/无默认。
- **合并建议**：PR #9 **APPROVE_WITH_CONDITIONS**（先处理 P41-03、P41-01/02、P41-04/06 及性能差距/负责人接受；PR #9 → PR #10 顺序建议）；PR #10 **APPROVE_WITH_CONDITIONS**（文档/测试；建议 PR #9 后合并并复核 CI/组合树）；详见 `docs/PHASE4_1_INDEPENDENT_REVIEW.md` 第十一节。本次未执行合并。

## 二、历史记录（保留，不删除）

- 2026-12-15：PR #5 后端核心合入；术语/年份/校验/契约调整（后由 12-17 合并替代）。
- 2026-12-17：PR #5→#6→#7→#8 合并；PR #2/#3 随 #6 入 main；PR #8 第三阶段任务 7–14；当时后端 126、前端 48+1。
- 2026-12-17：合并《经济规则确认表》为 `docs/ECONOMIC_RULE_CONFIRMATION.md`（仍待老师确认）。
- 2026-12-18：建立第四阶段独立审查分支，完成交接重构、Dropbox 扩展同步、main 独立模型审计、性能基线与 PR #9 首次复审（PR #9 当时 head b904823；六份报告、独立测试/脚本见 `docs/PHASE4_INDEPENDENT_REVIEW.md` 等）。
- 2026-12-19：PR #9 修复到 fe1751b；完成 Phase 4.1 独立复审、旧版复现、新测试/工具、性能/HTTP/前端临时副本验证、文档与 Dropbox 同步；详细差异见 `CHANGELOG.md` 与 `docs/PHASE4_1_INDEPENDENT_REVIEW.md`。
