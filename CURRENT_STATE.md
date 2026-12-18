# 当前项目状态

**核查日期**：2026-12-18（Asia/Shanghai）
**main**：`ae6dfea40ec954308049013aa1a018ff19f339fe`（`main` 与本地 `origin/main` 一致；工作区干净）
**本轮独立审查分支**：`feature/phase4-audit-and-handoff`（基于 main `ae6dfea`；待合并 PR，见 `PROJECT_INDEX.md`）
**已核实方式**：`git rev-parse` / `git status` / `git worktree list` / `gh pr list` / `gh run list` / 实际测试（命令与结果见下文）；不照抄旧文档结论。

## 一、当前有效状态（截至核查时）

### 已合并到 main（已实际验证）

- **PR #5**（家庭仿真后端）、**PR #6**（前端整合/参数传导检测/数据能力）、**PR #7**（统计聚合、动态分组、政策效果分析、序列化契约）、**PR #8**（第三阶段任务 7–14）均已合并入 main；**PR #2、PR #3** 的内容随 PR #6 进入 main 并被 GitHub 标记 merged。
- main CI 最近记录成功（最后一次 main push 记录 `50082056485` 等通过）；PR #5–#8 的 merge 历史完整，未重写历史。
- **测试**：`python -B -m unittest discover -s tests` → **126 项通过**（main，2026-12-18 复核）；
  前端（main 工作树）`npx tsc --noEmit` 退出 0，`node node_modules/eslint/bin/eslint.js src vite.config.ts` 退出 0，
  Vitest **9 文件 48 项通过 + 1 项跨 PR 集成用例按设计跳过**，`vite build` 成功（仅有 >500kB chunk 警告）。
- **功能**：五级累进税（5/10/20/30/35% ±5pp）、社保医保 10%/1500 基准、捐赠税前扣除且第一版无额外上限、
  三账户守恒、基准/政策情景语义与年份边界、动态分组（仅统计、不改政策资格）、分层消费（显式比例）、
  不平等指标、交互/批量/保存复现/时点对比/导出（第三阶段 7–14）均已在 main。
- **契约**：后端提供 `wealthBasis`、`grossAssetsWan`/`netWealthWan`、人口与人口占比可用性、逐年 `taxThresholds`、
  `Metric` 对象、政策效果、资金明细、诊断；前端能读取真实后端序列化 JSON 夹具（49 项集成曾由 CI 验证）。

### 当前限制与仍未完成（main）

- **前端正式入口仍使用 demo 数据**：`frontend/src/main.tsx` 渲染 `<App />` 未注入 `loadSimulation`，生产构建默认 `demoWorldFrames`；开发预览可接受，但正式交付必须接入真实后端（见 `docs/FRONTEND_BACKEND_MAPPING.md` MAP-01）。
- **后端 main 尚无 HTTP 服务**；本地 FastAPI/参数元数据/追踪/教学解读在 PR #9 分支，尚未合并、尚未由前端接入。
- **传导链字段**：`effectiveTaxRate`、`taxableIncome`、`taxPaid`、`socialSecurityFund`、`socialSecurityIncome`、`socialSecurityUse`、`propertyIncome` 在 main 后端仍缺失（MAP-02）。
- **图一口径**：`totalIndicator` 为家庭总资产（不扣负债），图二财富占比为净财富；跨图口径与图一指标待负责人/老师确认（MAP-03；Q6/A8）。
- **参数接线**：main 响应无 `capabilities`；前端 fallback 仅支持 `scenario/strength/amount/intervention`；税率/门槛控件仍标“暂不影响曲线”（MAP-04）。
- **独立审查发现**（详见 `docs/ECONOMIC_MODEL_AUDIT.md`；以下问题均未修改生产源码）：
  - AUD-01 P2：`interaction_from_paths` 未校验初始账户/逐户初始储蓄；
  - AUD-02 P2：政策诊断忽略 `tax_threshold_schedule`/`donation_amount` 变化；
  - AUD-03 P1：`aggregate_results.json` 的 `policyEffects` 只含干预水平、无基准/效果，字段语义不符；
  - AUD-04 P2：导出缺少样本权重/人口/情景元数据；
  - AUD-05 P2：`weighted_quantile` 同收入整块塌缩/目标份额模式定位需明确（main 未默认启用，未发现初始比例被自动扩展为每年固定比例）；
  - AUD-06 P3：`reference/model.py` 仍是旧规格 oracle（无 2% 资产收益等）；
  - AUD-07 P2：政策效果占比单位 `pp` 与顶层 `percentage_point`/交互与导出单位不一致。
- **独立测试基线（本审查分支）**：新增 `tests/test_phase4_audit.py` 后全量 **141 项通过（expected failures=4，均对应上述待修问题）**；其中审计测试 15 项：11 通过 + 4 expectedFailure。
- **待老师确认**：见 `docs/TEACHER_CONFIRMATION_SIMPLIFIED.md` 与 `docs/OPEN_QUESTIONS.md`；八项经济规则确认表已合入 main 但仍是待确认讨论稿，未因此修改代码/已确认规则。

### 未合并的开发/审查分支

- **PR #9**：`feature/phase4-backend-integration` → main，head `b90482358ffc2a7f10e31fa14dfddbe3842548b6`，open、non-draft、mergeable、CI `unittest` 与 `frontend-contract-integration` 通过；Codex 自报 137 项后端测试通过、性能仍未达到 1/2/10 秒目标。**尚未合并**。
  - 本轮独立复审结果：137 项测试通过；独立审计测试在 PR #9 上 15 项（4 expectedFailure，仍与 AUD-01/02 相同）；50 户 12 年同 fixture 对照 main **52,183 个数值最大绝对差 0.0**；真实 loopback HTTP 50 年 51 快照、前置一致/第 16 年首次允许差异，前端适配器集成 5 项通过。
  - 复审发现：policy 中 `spending_fraction`/`wealth_basis` 被 `Changes` 接受但 `/api/compare` 422 拒绝；错误消息过于笼统；`capabilities.supportedParameters` 缺少 `amount`；`timing` 模板元数据与实际请求不一致；PR #9 未修复 main 的 AUD-01/02/03/04/07。详见 `docs/PHASE4_INDEPENDENT_REVIEW.md`。
- **PR #4**：`aidmkk-patch-1-1`（仅新增 `ideal_review.md`）仍 open；建议仅保留为讨论记录、不合并（见 `docs/PR4_REVIEW.md`）；本轮未评论/关闭/合并。
- 独立审查分支 `feature/phase4-audit-and-handoff`：新增六份审查报告、独立 oracle 测试、性能基线与验证脚本；**待审查，未合并**；不改生产源码。

### 仅设计/待决定（不是已实现）

- 前端 `loadSimulation` 正式接入、`capabilities`/税率门槛请求映射、传导字段接入、图一口径统一、页面对真实服务的错误/不可用态联调；
- PR #9 的 HTTP/参数元数据/家庭追踪/教学解读合并与前端接入；
- 老师未确认的经济规则（资产收益基数/负财富、税档门槛/免征额/税基、分组比例与阈值、阈值指数化、社保结转/兜底、消费率/动用储蓄、捐赠基额/30% 上限/流向、图一指标等）；
- 随机扰动分布/UI seed、负储蓄、慈善管理费/项目拨付、外生 GDP 等高级扩展。

## 二、历史记录（以下为过去状态，已被上文替代）

- 2026-12-15：PR #5 后端核心合入，前端术语/年份/校验/契约调整；当时 main 仍缺少第三阶段与合并后的集成（后被 12-17 合并替代）。
- 2026-12-17：按 PR #5 → #6 → #7 → #8 合并；PR #2/#3 随 #6 进入 main；PR #8 第三阶段任务 7–14 合入；合并冲突采用 PR #6 短版本文档；后端 126 项、前端 48+1 项测试通过。
- 2026-12-17：合并《经济规则确认表_八项核心口径》为 `docs/ECONOMIC_RULE_CONFIRMATION.md`（仍待老师确认）。
- 2026-12-18：建立第四阶段独立审查分支，完成交接文档重构、Dropbox 扩展同步、独立模型审计、性能基线与 PR #9 复审（详见 `CHANGELOG.md` 与 `PROJECT_INDEX.md`）。
