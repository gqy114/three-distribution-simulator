# 项目索引（PROJECT_INDEX）

**项目名称**：三次分配动态仿真教学平台（Three Distribution Simulator）
**GitHub**：https://github.com/gqy114/three-distribution-simulator
**最后核查**：2026-12-18（Asia/Shanghai）
**当前 main**：`ae6dfea40ec954308049013aa1a018ff19f339fe`（`feature/phase4-audit-and-handoff` 基于此提交审查）
**当前阶段**：PR #5–#8 已合并 main；PR #9（第四阶段后端本地 HTTP/性能/参数元数据/追踪/教学解读）待审查未合并；本独立审查 PR **#10**（`feature/phase4-audit-and-handoff` → main，https://github.com/gqy114/three-distribution-simulator/pull/10）的文档/测试/报告待审查未合并；PR #4 待负责人处理。

## 仓库与 Dropbox 的关系

- 源代码、测试、配置与 PR 以 **GitHub/本地 Git 仓库**为准（仓库根：`outputs/three-distribution-simulator`）。
- **Dropbox** 只保存项目交接/上下文 Markdown 的平铺副本，方便跨会话/AI 读取；不是代码仓库，不存放源代码、密钥或完整虚拟家庭数据。
- 同步方向为**仓库/审查分支 → Dropbox 单向**；Dropbox 中的独立内容（如 `DSH_OPERATIONS_LOG.md`、历史审查报告）保留，不删除。同步后需逐份重新读取核对；本地写入成功不等于云端同步完成（需 Dropbox 客户端运行及上传记录验证）。

## 必读文件顺序

1. `AGENTS.md`（协作规范、术语、写入边界）
2. `DSH_WORKFLOW.md`（DSH 角色与交接流程）
3. `CURRENT_STATE.md`（当前有效状态；本文件顶部含核查日期/提交）
4. `NEXT_TASKS.md`（未决规则与第四阶段任务/负责人/验收）
5. `TECHNICAL_DECISIONS.md`（老师确认/负责人决定/工程实现/待审查建议/历史）
6. `docs/MODEL_SPEC.md`、`docs/PARAMETERS.md`、`docs/MATHEMATICAL_MODEL.md`
7. `CHANGELOG.md`
8. `docs/OPEN_QUESTIONS.md`、`docs/MODEL_ASSUMPTIONS.md`、`docs/ECONOMIC_RULE_CONFIRMATION.md`
9. 审查入口：`docs/PHASE4_INDEPENDENT_REVIEW.md`（总报告）与下列专项报告

## 文档来源分支与状态（Dropbox 平铺副本同源）

| Dropbox 文件 | 仓库来源 | 来源分支/提交 | 状态 |
| --- | --- | --- | --- |
| `AGENTS.md`、`DSH_WORKFLOW.md` | 根目录同名 | main `ae6dfea` | 已合并 |
| `CURRENT_STATE.md`、`NEXT_TASKS.md`、`TECHNICAL_DECISIONS.md`、`CHANGELOG.md`、`PROJECT_INDEX.md` | 根目录同名 | `feature/phase4-audit-and-handoff`（基于 `ae6dfea`） | **待合并审查分支** |
| `MODEL_SPEC.md`、`PARAMETERS.md`、`MATHEMATICAL_MODEL.md`、`VISUALIZATION_SPEC.md`、`PROJECT_PLAN.md` | `docs/` 同名 | main `ae6dfea` | 已合并 |
| `ECONOMIC_RULE_CONFIRMATION.md`、`BACKEND_PHASE3_REPORT.md`、`OPEN_QUESTIONS.md`、`MODEL_ASSUMPTIONS.md` | `docs/` 同名 | main `ae6dfea` | 已合并 |
| `API_CONTRACT.md`、`PERFORMANCE_REPORT.md`、`PHASE4_BACKEND_REPORT.md`、`BACKEND_INTEGRATION_GUIDE.md` | `docs/` 同名 | `feature/phase4-backend-integration`（PR #9，head `b904823`） | **待合并（PR #9）** |
| `PHASE4_INDEPENDENT_REVIEW.md`、`ECONOMIC_MODEL_AUDIT.md`、`PERFORMANCE_BASELINE.md`、`FRONTEND_BACKEND_MAPPING.md`、`TEACHER_CONFIRMATION_SIMPLIFIED.md`、`PR4_REVIEW.md` | `docs/` 同名 | `feature/phase4-audit-and-handoff` | **独立审查结果（待合并 PR；不替代正式技术决策）** |
| `PR5_REVIEW_STATUS.md` | Dropbox 原始文件 | 2026-12-15 历史内容 | 已合并归档（保留历史正文，顶部加归档横幅） |
| `DSH_OPERATIONS_LOG.md` | Dropbox 原始文件 | 持续追加 | 保留全部历史 |
| `REVIEW_2026-12-10_*.md` | Dropbox 历史审查 | 2026-12-10 | 保留历史 |

> 审查分支文档合并前以对应的 PR/分支为准；Dropbox 索引会在 PR 合并后更新状态。

## 各 Agent 负责人

- **Codex**：生产实现、核心模型落地、架构、测试与集成；维护 PR #9 及后续修复；不得把未确认参数写成默认。
- **DSH（本轮）**：独立审查负责人、测试负责人、跨端上下文维护；工作分支 `feature/phase4-audit-and-handoff`（独立 worktree），仅文档/测试/benchmark/审查报告；不修改生产源码、不合并、不推 main、不使用管理员绕过；发现通过报告与独立测试反馈 Codex。
- **前端协作者**：`frontend/` 正式接入 `loadSimulation`、参数能力/请求映射、传导字段、不可用态与课堂设备验收（见 `NEXT_TASKS.md`、`FRONTEND_BACKEND_MAPPING.md`）。
- **项目负责人**：合并决定（PR #9、审查 PR、PR #4 处理）、待负责人决策的工程/产品问题确认；不使用未经确认的经济规则。
- **老师**：确认 `TEACHER_CONFIRMATION_SIMPLIFIED.md` 中的 C 类经济口径；确认前保持显式配置/无默认。

## 尚未解决的问题（摘要）

1. **老师待确认**：资产收益基数/负财富、税档门槛/免征额/税基、五组精确份额/阈值/重分组、阈值指数化、社保结转/补发/政府兜底、消费率/动用储蓄、捐赠基准/30% 上限/流向、图一总量指标（详见 `TEACHER_CONFIRMATION_SIMPLIFIED.md`）。
2. **PR #9 复审问题**（详见 `PHASE4_INDEPENDENT_REVIEW.md`）：policy 的 `spending_fraction`/`wealth_basis` 被请求模型接受但 `/api/compare` 422 拒绝；`INVALID_MODEL` 错误信息过泛；`capabilities.supportedParameters` 缺 `amount`；`timing` 模板元数据不一致；未修复 main 的 AUD-01/02/03/04/07；3000 户 50 年性能未达 1/2/10 秒目标（优化但未达标）。
3. **main 独立审计发现**（`ECONOMIC_MODEL_AUDIT.md`）：AUD-01 P2 交互路径校验缺口；AUD-02 P2 诊断漏报 schedule/donation_amount；AUD-03 P1 聚合 JSON 政策效果语义/缺基准与差值；AUD-04 P2 导出缺权重/人口/情景元数据；AUD-05 P2 `weighted_quantile` 模式定位/同值整块风险；AUD-06 P3 参考内核文档限制；AUD-07 P2 占比单位 `pp` vs `percentage_point`。
4. **前后端映射**（`FRONTEND_BACKEND_MAPPING.md`）：MAP-01 正式入口仍 demo；MAP-02 传导链 7 字段缺失；MAP-03 图一总资产 vs 图二净财富口径混用；MAP-04 参数能力/税率门槛未传导；MAP-05/06/07 P2/P3。
5. **PR #4**：`ideal_review.md` 基于 12-14 旧实现，建议不合并、仅保留讨论记录或关闭；本轮未评论/关闭/合并（详见 `PR4_REVIEW.md`）。

## 最新审查报告入口

- 审查 PR：https://github.com/gqy114/three-distribution-simulator/pull/10（`feature/phase4-audit-and-handoff` → main，待审查）
- 总报告：`docs/PHASE4_INDEPENDENT_REVIEW.md`（独立审查结果，不替代正式技术决策）
- 模型：`docs/ECONOMIC_MODEL_AUDIT.md`
- 性能：`docs/PERFORMANCE_BASELINE.md`（环境、4 规模 × 6 负载、首次/中位数、独立内存、热点、优化建议）
- 前后端契约：`docs/FRONTEND_BACKEND_MAPPING.md`
- 老师确认简化稿：`docs/TEACHER_CONFIRMATION_SIMPLIFIED.md`
- PR #4：`docs/PR4_REVIEW.md`
- 测试/工具：`tests/test_phase4_audit.py`、`scripts/phase4_audit_benchmark.py`、`scripts/phase4_audit_snapshot.py`、`scripts/phase4_audit_pr9_verify.py`

## 本轮验证摘要（2026-12-18）

- main：`python -B -m unittest discover -s tests` 126 项通过；前端 48 项通过 + 1 跳过（tsc/ESLint/build 通过）。
- 审查分支：141 项通过（expected failures=4，对应 AUD-01/02 复现）；compileall 通过。
- PR #9：Codex 自有 137 项通过；独立审计测试 15 项（4 expectedFailure 同上）；main vs PR #9 同 fixture 50 户×12 年 52,183 个数值最大绝对差 0.0；真实 loopback HTTP 50 年 51 快照/前置一致/第 16 年首次差异；真实 HTTP 载荷经前端适配器 5 项通过。
- 性能基线：见 `docs/PERFORMANCE_BASELINE.md`（main 与 PR #9 的 4 规模 × 6 负载、首次/中位、独立内存、热点；3000 户 50 年 PR #9 仍高于 1/2/10 秒目标；虚拟教学数据，非现实分布）。
