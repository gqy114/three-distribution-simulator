# 已确认的技术决策

**最近核查**：2026-12-19；**main**：`ae6dfea`；**本轮审查对象**：PR #9 head `fe1751b`；**审查分支**：`feature/phase4-audit-and-handoff`（PR #10，待合并）。
本文件区分：**老师确认**、**项目负责人决定**、**工程实现**、**待审查建议**、**历史与被取代**。
待老师确认的经济规则不因进入本文件而升级为正式规则；未确认项保持显式配置，不设默认值。

## 一、老师确认（CONFIRMED_BY_TEACHER，2026-12-09 及此前记录）

依据：`docs/MODEL_SPEC.md`、`docs/PARAMETERS.md`、`docs/FIRST_VERSION_ASSUMPTIONS_REPLY.md`、`docs/MODEL_ASSUMPTIONS.md`。

- Agent 单位是家庭；仿真 0～50 年，年末快照 1～50，第 0 年为初始状态。
- 劳动收入按基期值每年复利增长 5%（`L_t = L_0 × 1.05^t`）。
- 固定资产收益每年按期初实际家庭财富计提 2%（基数总资产/净财富仍待确认，见 A1）。
- 净财富 = 储蓄 + 固定资产 − 负债；初始负债：中间三个收入阶层按自身固定资产约 30% 生成并允许有界扰动，两端阶层为零。
- 所得税：五级超额累进；初始边际税率 5%、10%、20%、30%、35%；每档上下 5 个百分点且严格递增。
- 社保医保：实际税收收入的 10% 用于低收入家庭；基准给付标准 1500 元/户/年；政策干预情景可调整。
- 第三次分配：仅高收入家庭参与；强度系数 λ 与逐户基准金额 M（单位元）；捐赠税前扣除，第一版不设额外扣除上限。
- 三账户（家庭、政府、公益）资金守恒。
- 情景语义：基准情景维持干预前规则；政策干预情景自指定时点起变更；政策效果 = 同年同组政策干预情景 − 基准情景。
- 课堂只读后端正式数据；开发预览允许显式 Mock；离线 Demo 只用于展示，不能作为正式计算依据。

> 2026-12-17 的《经济规则确认表》中的“建议口径”（如 6 万免征额、现行前 5 级税率/门槛、30% 扣除上限、消费率 0.9/0.5、通胀指数化等）**不是老师确认项**；其中与已确认规则冲突的建议不得直接采用。

## 二、项目负责人决定

- **A1（2026-12-15）**：PR #5 → #2 → #3 的合并顺序（后由 2026-12-17 实际合并顺序 #5 → #6 → #7 → #8 取代，见历史）；主文档采用短版本，长版本归档 `docs/FRONTEND_LOG.md`。
- **A2**：先修复四项 P0 再审查/推送/合并（已执行）。
- **A3**：Mock 仅用于开发；不要求额外 UI 徽标；生产/正式交付必须由后端提供结果。
- **A4**：保留完整三次分配机制；基准情景 = 干预前规则、政策始终不调整；政策干预情景在指定时点引入新政策；术语统一为“基准情景 / 政策干预情景 / 模型基准规则”，禁用“未干预世界 / 无政策”；新旧术语对照保留在 `AGENTS.md`、`backend/README.md`、`docs/FRONTEND_LOG.md`。
- **A5（2026-12-15）**：加入 `pyproject.toml` 与最小 CI（已落地；PR #9 扩展 API/前端集成 CI）。
- **合并执行（2026-12-17）**：PR #5/#6/#7/#8 按依赖顺序以 merge commit 合并，管理员绕过“需 1 个批准评审”规则；未 force push、未删除分支；PR #2/#3 随 #6 自动标记 merged；PR #4 留待处理。
- **第四阶段授权（2026-12-18，本轮任务）**：DSH 作为独立审查负责人/测试负责人/跨端上下文维护；授权维护交接 Markdown、更新 Dropbox、创建独立审查报告、在独立分支/worktree 写测试与 benchmark、提交推送自己的文档/测试分支并创建 PR、在 Codex 交付后读取其分支独立复测；**不修改生产源码（backend/reference/frontend 业务）、不修改 Codex 分支、不覆盖他人未提交内容、不直接推送 main、不合并 PR、不使用管理员绕过、不 force push/reset/clean、不关闭 PR、不修改已确认经济参数、不把源码/密钥/完整虚拟家庭数据上传 Dropbox**。
- **审查问题处理原则**：发现通过报告、独立复现测试与修复建议反馈 Codex；不自行合并/关闭 PR；需要老师裁定的经济规则不由工程擅自决定。

## 三、工程实现（已落地/已核实）

- 领域层 Python 3.11+ 标准库（`backend/`），参考内核 `reference/model.py` 仅作税额/负债/会计 oracle（不实现 2% 资产收益等生产规则）；前端 React 19 + TypeScript + Vite + ECharts，Node 24。
- 51 个快照（第 0 年初始 + 1..50 年末）；年份语义：`year <= intervention_year` 采用基准规则，首个可能受影响的年末快照为 `intervention_year + 1`；前端 `firstAffectedYear(n)=n+1`、`isAffected(year, n)=year > n`，无二次加减。
- 显式配置：`Rules.wealth_basis`（`assets`/`net`）、四税档门槛、五档税率（±5pp/严格递增）、`medical_surplus`（`carry`/`redistribute_low`）、`charity`（`reserve`/`cash_equal_low`）、`ConsumptionPolicy`（uniform/group，候选机制报错）、`GroupingConfig`（fixed_initial/fixed_threshold/weighted_quantile，仅 `annual_income`）。
- 动态分组只改统计口径，不改变社保/捐赠等政策资格（资格按初始 `HouseholdAgent.group`）；阈值序列必须由调用方逐年显式提供，无自动通胀/指数化。
- 三账户年度守恒由引擎审计（`_audit_flows`、现金账对账）；不平等指标权重使用 `household.weight`，人口 = 权重×人数；负净财富/零分母/非正总量返回不可用，不裁剪不补 0。
- 基准与政策路径同起点；干预前快照一致；`compare` 要求基准为 five_bracket 且 1500 给付标准；`no_redistribution` 仅作敏感性实验（零税率/零强度）。
- 第三阶段功能：交互 `E=Z23−Z2−Z3+Z0`（占比用百分点）；批量实验原子校验；保存/加载/复现仅接受 `DonationPolicy` 白名单、无 eval/exec、样本摘要校验；时点对比提供等持续年数且不外推；六类导出（utf-8-sig、单位/可用性原因、零 vs 缺失区分）。
- 契约：后端 `Metric` 对象（value/unit/available/reason）；`wealthBasis`、`grossAssetsWan`/`netWealthWan`、人口可用性、逐年 `taxThresholds`；`units.money="wan-yuan"`、`shares/taxRates="ratio"`；GDP 明确不可用。
- 前端当前实现：三图共享同一 `year`/`worlds`；纺锤以 `populationShare` 为宽度，缺人口/占比显示不可用，不以户数回退；`wealthBasis="net_wealth"` 时图二金额使用 `netWealthWan`；生产入口尚未注入 `loadSimulation`（仍 demo，见 MAP-01）。
- 测试基线（main，2026-12-18 复核）：后端 126 项；前端 48 项 + 1 项跳过；`tsc`/ESLint/构建通过；main CI 最近记录成功。

## 四、待审查建议（尚未成为已确认决策）

- **PR #9 第四阶段后端（`feature/phase4-backend-integration`，head `11db25a`，2026-12-19 晚小范围复审）**：在 `fe1751b` 上修复 P41-01～08：外部交互路径重放（逐户/账户/balance_error/donor_bases/强制 applied_rules）、回调基数记录且诊断零重复调用、能力别名 `tax0..tax4`/`tax0Limit..`、`simulateBaselineEditable` 单路径例外、summary 按需构建、基准缓存键排除 output_level、动态导出 `currentGroupExported=false`/`groupingWarning`、`percentage_point` 文档。独立验证：旧 fe1751b 4 expectedFailure + 1 skip 复现，11db25a base 15/15 + Phase41 14/14 普通通过、verify 58/58、快照 56,801 数值差 0、组合树 178 项通过、旧 main 兼容 155 项（137 通过+14 跳过+4 expectedFailure）；真实 HTTP 前端税率 9 键全部 wired；独立 3000×50 性能 single 0.867≤1s、compare 1.541≤2s、interaction 5.406≤10s、cache hit 42–51ms≤500ms 达成，summary HTTP 4.012s>3s 未达。**仍待合并**；PR #9 建议 **APPROVE_WITH_CONDITIONS**（仅余 summary≤3s/负责人明确接受；PR #9→PR #10）。详见 `docs/PHASE4_1_1_REVERIFY.md`。
- **PR #9 第四阶段后端（`feature/phase4-backend-integration`，head `fe1751b`，2026-12-19 上一轮）**：在 `b904823` 基础上修复 AUD-01/02/03/04/05/07 与 PR9-01/02/03/04，新增 summary/full、response/baseline 缓存、replay 输入、参数权限拆分、结构化中文错误、timing 元数据、传导字段（5 组级 + 帧级社保）、性能优化（复用分组历史/前缀统计/税表/税检）。CI 通过，Codex 147 项通过；独立复审：base 15/15、新 Phase4.1 13 项（9 通过 + 4 expectedFailure 新发现）、verify 58/58、旧新 52,183 共同数值差 0.0；P0=0。**仍待合并**；合并建议 **APPROVE_WITH_CONDITIONS**（PR #9 → PR #10）：需关闭 P41-03（税率能力键，P1）、P41-01/02（交互 metadata 完整性，P2）、明确 P41-04/06、处理 P41-05/PR9-PERF-01（single≤1s、summary≤3s 未达，继续优化或负责人接受）；详见 `docs/PHASE4_1_INDEPENDENT_REVIEW.md` / `PHASE4_1_ISSUE_TRACKER.md`。
- **Phase 4.1 复审结论（2026-12-19，不替代负责人合并决定）**：核心模型与冻结规则可信任（P0=0；数值零差）；PR #9 后端 API/错误/capabilities/summary/full/缓存基本可联调；前端正式入口仍 demo、帧级社保字段/税率键未接、图一口径未确认、课堂设备未验收，**尚不具备课堂演示条件**；真实 HTTP 前端临时副本 full 53/53、summary 52 通过+1 跳过（适配器测试≠页面验收）。新发现 P41-01..08（见追踪表）。
- **独立审查发现（main/PR #9）**：`docs/ECONOMIC_MODEL_AUDIT.md` AUD-01–07；`docs/FRONTEND_BACKEND_MAPPING.md` MAP-01–07；`docs/PERFORMANCE_BASELINE.md`；`docs/PR4_REVIEW.md`。建议修复/处理归属见各报告，不直接改写生产代码。
- **`weighted_quantile` 定位**：建议标注为“目标份额实验模式”，不作为自然重分组默认；默认/推荐 `fixed_initial` 或 `fixed_threshold`；是否在同收入块给出诊断待负责人决定（AUD-05）。
- **性能目标**：PR #9 报告显示 3000 户 50 年三类目标（1/2/10 秒）尚未达到；独立基线见 `docs/PERFORMANCE_BASELINE.md`；继续优化或调整目标须负责人确认。
- **PR #4**：建议不合并，作为讨论记录保留或关闭；详见 `docs/PR4_REVIEW.md`（本轮未评论/关闭/合并）。

## 五、历史与被取代关系

- 2026-12-08：项目文档、示例数据占位、跨对话交接规范建立。
- 2026-12-09：五级税制、收入 5% 复利、2% 资产收益、社保 10%、公益捐赠口径确认；8 项未定规则清单形成。
- 2026-12-15：PR #5 后端核心与 A1–A5 落地；当时合并顺序为 #5 → #2 → #3（**已被 2026-12-17 实际顺序 #5 → #6 → #7 → #8 取代；PR #2/#3 内容随 PR #6 进入 main**）。
- 2026-12-17：PR #5/#6/#7/#8 合并；PR #7 根交接文档冲突按 PR #6 短版本解决并追加合并状态；合并管理与未 force push 记录见上。
- 2026-12-18：八项经济规则确认表合并（待老师确认）；第四阶段独立审查启动；Dropbox 同步范围扩展与索引建立；无新增已确认经济决策。
- 2026-12-19：PR #9 修复至 `fe1751b` 后完成 Phase 4.1 独立复审、旧版复现、兼容测试/工具、性能/HTTP/前端临时副本验证、报告与 Dropbox 同步；无新增老师确认经济规则；未修改生产源码/未合并 PR/未推 main；PR #9/PR #10 合并与性能差距、P41 问题处理留负责人决定。
- 2026-12-19 晚：PR #9 修复至 `11db25a`，小范围复审关闭 P41-01～08，验证回调/导出警告/跨等级缓存/性能与 PR9+PR10 组合兼容；single 目标达成、summary 目标仍差；无新增经济规则/源码修改/合并。Dropbox 由 DSH 同步。
