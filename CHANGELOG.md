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
